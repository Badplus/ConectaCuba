"""Regression tests for authorization, commercial stock and accounting (isolated SQLite)."""
import os
import tempfile
import unittest
import uuid
from urllib.parse import urlsplit, urlunsplit, urlencode, parse_qsl
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from app import create_app, db
from app.models import User, Listing, ListingCategory, InventoryAccess, InventoryProduct, InventoryMovement, InventoryListingLink
from app.routes import market_category


class MarketIntegrityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.pg_url = os.getenv("TEST_POSTGRES_URL")
        self.pg_schema = None
        db_url = "sqlite:///" + str(Path(self.temp.name) / "test.db")
        if self.pg_url:
            # The CI database is disposable, and every test receives a unique schema.
            import psycopg
            from psycopg import sql
            self.pg_schema = "test_" + uuid.uuid4().hex
            with psycopg.connect(self.pg_url, autocommit=True) as conn:
                conn.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(self.pg_schema)))
            parts = urlsplit(self.pg_url)
            db_url = urlunsplit((parts.scheme,parts.netloc,parts.path,
                       urlencode([*parse_qsl(parts.query),("options","-csearch_path="+self.pg_schema)]),parts.fragment))
        self.env = patch.dict(os.environ, {
            "DATABASE_URL": db_url,
            "SECRET_KEY": "test-key-not-for-production",
            "TURNSTILE_SITE_KEY": "test-site",
            "TURNSTILE_SECRET_KEY": "test-secret",
        })
        self.env.start()
        self.turnstile = patch("app.routes.turnstile_valid", return_value=True)
        self.turnstile.start()
        self.app = create_app()
        self.app.config["TESTING"] = True
        self.client = self.app.test_client()
        with self.app.app_context():
            users = []
            for name, role, admin in (("general", "comprador", True), ("bodega", "admin_bodega", False), ("other", "admin_bodega", False), ("buyer", "comprador", False)):
                user = User(full_name=name, phone=name, role=role, approved=True, is_admin=admin,
                            municipality="Mella", address="test address")
                user.set_password("test-password-1234")
                users.append(user)
            db.session.add_all(users)
            db.session.flush()
            self.admin, self.owner, self.other, self.buyer = [u.id for u in users]
            db.session.add(InventoryAccess(user_id=self.owner, granted_by=self.admin))
            db.session.add(InventoryAccess(user_id=self.other, granted_by=self.admin))
            product = InventoryProduct(owner_id=self.owner, name="Arroz", unit="kg", quantity=Decimal("101"),
                                       average_cost=Decimal("10"), sale_price=Decimal("15"))
            listing = Listing(owner_id=self.owner, kind="oferta", product="Arroz", quantity=101,
                              unit="kg", price=15, municipality="Mella", coverage="municipio", active=True)
            listing.category_record = ListingCategory(name="Alimentos")
            db.session.add_all([product, listing])
            db.session.commit()
            self.product, self.listing = product.id, listing.id

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.engine.dispose()
        if self.pg_schema:
            import psycopg
            from psycopg import sql
            with psycopg.connect(self.pg_url,autocommit=True) as conn:
                conn.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(self.pg_schema)))
        self.turnstile.stop()
        self.env.stop()
        self.temp.cleanup()

    def csrf(self, client=None):
        client = client or self.client
        client.get("/login")
        with client.session_transaction() as session:
            return session["_csrf_token"]

    def post(self, path, data=None, client=None):
        client = client or self.client
        return client.post(path, data={"_csrf": self.csrf(client), **(data or {})})

    def login(self, phone, client=None, path="/login"):
        client = client or self.client
        return self.post(path, {"phone": phone, "password": "test-password-1234"}, client)

    def test_admin_identity_required_and_legacy_flag_ignored(self):
        with self.client.session_transaction() as session:
            session["admin_ok"] = True
        self.assertEqual(self.client.get("/admin").status_code, 302)
        self.login("general", path="/admin/login")
        self.assertEqual(self.client.get("/admin").status_code, 200)
        self.assertIn(b"Editar publicaci", self.client.get(f"/listing/{self.listing}").data)
        self.login("buyer")
        self.assertEqual(self.client.get("/admin").status_code, 403)
        self.assertEqual(self.post(f"/listing/{self.listing}/delete").status_code, 403)

    def test_password_change_invalidates_other_session(self):
        other_client = self.app.test_client()
        self.login("general")
        self.login("general", client=other_client)
        self.assertEqual(other_client.get("/admin").status_code, 200)
        self.assertEqual(self.post("/account/password", {"current_password":"test-password-1234",
                            "new_password":"new-test-password-1234"}).status_code, 302)
        self.assertEqual(self.client.get("/admin").status_code, 200)
        self.assertEqual(other_client.get("/admin").status_code, 302)

    def test_registration_creates_authenticated_session(self):
        response = self.post("/register", {"full_name":"Test buyer","phone":"new-buyer","password":"another-strong-password",
                             "role":"comprador","municipality":"Mella","address":"test"})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.client.get("/account/password").status_code, 200)

    def test_owner_isolation_and_zero_stock(self):
        self.login("other")
        self.assertEqual(self.post(f"/inventory/product/{self.product}/link", {"listing_id":str(self.listing)}).status_code,403)
        self.assertEqual(self.post(f"/inventory/product/{self.product}/movement",{"kind":"sale","quantity":"1","unit_price":"15"}).status_code,403)
        self.assertEqual(self.client.get(f"/inventory/report?owner={self.owner}").status_code,403)
        self.login("bodega")
        self.assertEqual(self.post(f"/inventory/product/{self.product}/link",{"listing_id":str(self.listing)}).status_code,302)
        self.assertEqual(self.post(f"/inventory/product/{self.product}/movement",{"kind":"sale","quantity":"101","unit_price":"15"}).status_code,302)
        with self.app.app_context():
            self.assertEqual(db.session.get(InventoryProduct,self.product).quantity,Decimal("0"))
            self.assertEqual(db.session.get(Listing,self.listing).quantity,0)
            self.assertTrue(db.session.get(Listing,self.listing).active)
        visitor = self.app.test_client()
        self.assertEqual(visitor.get(f"/listing/{self.listing}").status_code,404)
        self.assertEqual(self.post(f"/listing/{self.listing}/moderate",{"action":"deactivate"}).status_code,302)
        self.post(f"/inventory/product/{self.product}/movement",{"kind":"entry","quantity":"2","unit_cost":"10","unit_price":"15"})
        with self.app.app_context():
            self.assertEqual(db.session.get(Listing,self.listing).quantity,2)
            self.assertFalse(db.session.get(Listing,self.listing).active)

    def test_report_counts_more_than_100_movements(self):
        with self.app.app_context():
            db.session.add_all([InventoryMovement(product_id=self.product,owner_id=self.owner,actor_id=self.owner,kind="sale",
                              quantity=Decimal("1"),unit_cost=Decimal("10"),unit_price=Decimal("15")) for _ in range(101)])
            db.session.commit()
        self.login("bodega")
        inventory = self.client.get("/inventory")
        report = self.client.get("/inventory/report")
        self.assertEqual(inventory.status_code,200)
        self.assertEqual(report.status_code,200)
        self.assertIn(b"505.00",inventory.data)
        self.assertIn(b"505.00",report.data)
        self.assertIn(b"1515.00",inventory.data)
        self.assertIn(b"1515.00",report.data)
        pdf = self.client.get("/inventory/report.pdf")
        self.assertTrue(pdf.data.startswith(b"%PDF-"))

    def test_linked_edit_cannot_override_stock_or_unit(self):
        self.login("bodega")
        self.post(f"/inventory/product/{self.product}/link",{"listing_id":str(self.listing)})
        fields={"product":"Arroz","category":"Alimentos","quantity":"999","price":"25","unit":"kg",
                "municipality":"Mella","coverage":"municipio"}
        self.assertEqual(self.post(f"/listing/{self.listing}/edit",fields).status_code,302)
        with self.app.app_context():
            listing=db.session.get(Listing,self.listing)
            self.assertEqual(listing.quantity,101)
            self.assertEqual(listing.price,25)
        self.assertEqual(self.post(f"/listing/{self.listing}/edit",dict(fields,unit="lb")).status_code,400)
        self.post(f"/inventory/product/{self.product}/movement",{"kind":"sale","quantity":"102","unit_price":"25"})
        with self.app.app_context():
            self.assertEqual(db.session.get(InventoryProduct,self.product).quantity,Decimal("101"))
            self.assertEqual(InventoryMovement.query.count(),0)

    @unittest.skipUnless(os.getenv("TEST_POSTGRES_URL"),"Requires isolated CI PostgreSQL")
    def test_concurrent_sales_cannot_oversell(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        barrier = Barrier(2)
        def sale():
            client=self.app.test_client()
            self.login("bodega",client=client)
            token=self.csrf(client)
            barrier.wait(timeout=10)
            return client.post(f"/inventory/product/{self.product}/movement",
                   data={"_csrf":token,"kind":"sale","quantity":"70","unit_price":"15"}).status_code
        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes=list(pool.map(lambda _:sale(),range(2)))
        self.assertEqual(outcomes,[302,302])
        with self.app.app_context():
            self.assertEqual(db.session.get(InventoryProduct,self.product).quantity,Decimal("31"))
            self.assertEqual(InventoryMovement.query.count(),1)

    def test_chat_incremental_and_private(self):
        self.login("buyer")
        sent=self.client.post(f"/chat/{self.owner}",data={"_csrf":self.csrf(),"body":"hola"},
                              headers={"Accept":"application/json"})
        self.assertTrue(sent.get_json()["ok"])
        messages=self.client.get(f"/api/chat/{self.owner}/messages?after=0").get_json()["messages"]
        self.assertEqual(len(messages),1)
        self.assertEqual(self.client.get(f"/api/chat/{self.owner}/messages?after={messages[0]['id']}").get_json()["messages"],[])
        self.login("other")
        self.assertEqual(self.client.get(f"/api/chat/{self.owner}/messages?after=0").get_json()["messages"],[])

    def test_explicit_and_legacy_categories(self):
        with self.app.app_context():
            av = Listing(owner_id=self.owner, kind="oferta", product="Aguacate", quantity=3, unit="kg",
                         price=10, municipality="Mella", coverage="municipio")
            db.session.add(av)
            db.session.commit()
            self.assertEqual(market_category(av), "Alimentos")
        self.login("bodega")
        self.post("/publish", {"kind":"oferta","product":"Otro","custom_product":"Producto sin palabra reconocible",
                  "category":"Hogar","quantity":"5","unit":"unidad","price":"25","municipality":"Mella","coverage":"municipio"})
        self.assertIn(b"Producto sin palabra reconocible", self.client.get("/?category=Hogar").data)
        self.assertNotIn(b"Producto sin palabra reconocible", self.client.get("/?category=Alimentos").data)
        self.assertIn(b"Aguacate", self.client.get("/?category=Alimentos").data)
        self.assertNotIn(b"Aguacate", self.client.get("/?category=Bebidas").data)

    def test_demotion_retires_publications_and_preserves_admin(self):
        self.login("general")
        self.assertEqual(self.post(f"/admin/user/{self.admin}/toggle").status_code,403)
        self.assertEqual(self.post(f"/admin/user/{self.owner}/role",{"role":"comprador"}).status_code,302)
        visitor=self.app.test_client()
        self.assertEqual(visitor.get(f"/listing/{self.listing}").status_code,404)

    def test_logout_requires_csrf_and_post(self):
        self.login("general")
        self.assertEqual(self.client.get("/logout").status_code,405)
        self.assertEqual(self.client.post("/logout").status_code,400)
        self.assertEqual(self.post("/logout").status_code,302)
        self.assertEqual(self.client.get("/admin").status_code,302)


if __name__ == "__main__":
    unittest.main()
