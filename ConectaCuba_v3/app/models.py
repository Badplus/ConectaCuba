from datetime import datetime

from flask_login import UserMixin
from sqlalchemy import DDL, event
from werkzeug.security import check_password_hash, generate_password_hash

from . import db


class User(UserMixin, db.Model):
    __tablename__ = "user"

    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(120), nullable=False)
    phone = db.Column(db.String(30), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False)
    municipality = db.Column(db.String(80), nullable=False)
    address = db.Column(db.String(255), nullable=False)
    approved = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    approved_at = db.Column(db.DateTime)
    province = db.Column(db.String, nullable=False, server_default="Santiago de Cuba")
    is_admin = db.Column(db.Boolean, nullable=False, server_default=db.text("false"))

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    @property
    def is_general_admin(self):
        return bool(self.is_admin and self.approved)

    @property
    def can_publish(self):
        return self.approved and self.role in {"vendedor", "admin_bodega"}

    @property
    def can_upload_photos(self):
        return self.approved and self.role == "admin_bodega"


class Listing(db.Model):
    __tablename__ = "listing"

    id = db.Column(db.Integer, primary_key=True)
    kind = db.Column(db.String(10), nullable=False)
    product = db.Column(db.String(120), nullable=False, index=True)
    custom_product = db.Column(db.String(120))
    quantity = db.Column(db.Float, nullable=False)
    unit = db.Column(db.String(20), nullable=False)
    price = db.Column(db.Float, nullable=False)
    municipality = db.Column(db.String(80), nullable=False)
    coverage = db.Column(db.String(30), nullable=False)
    description = db.Column(db.Text)
    active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    owner_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    photo_path = db.Column(db.String(255))
    province = db.Column(db.String, nullable=False, server_default="Santiago de Cuba")

    owner = db.relationship("User", backref="listings")
    items = db.relationship("ListingItem", back_populates="listing", cascade="all, delete-orphan")
    category_record = db.relationship("ListingCategory", uselist=False, lazy="selectin", cascade="all, delete-orphan")
    inventory_link = db.relationship("InventoryListingLink", uselist=False, lazy="selectin", cascade="all, delete-orphan")

    @property
    def display_product(self):
        return self.custom_product if self.product == "Otro" and self.custom_product else self.product


class ListingItem(db.Model):
    __tablename__ = "listing_item"

    id = db.Column(db.Integer, primary_key=True)
    listing_id = db.Column(db.Integer, db.ForeignKey("listing.id", ondelete="CASCADE"), nullable=False)
    product = db.Column(db.String, nullable=False)
    custom_product = db.Column(db.String)
    quantity = db.Column(db.Float, nullable=False)
    unit = db.Column(db.String, nullable=False)
    price = db.Column(db.Float, nullable=False)
    active = db.Column(db.Boolean, nullable=False, server_default=db.text("true"))
    created_at = db.Column(db.DateTime, nullable=False, server_default=db.func.now())
    updated_at = db.Column(db.DateTime, nullable=False, server_default=db.func.now())

    listing = db.relationship("Listing", back_populates="items")


class Notification(db.Model):
    __tablename__ = "notification"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    message = db.Column(db.String(500), nullable=False)
    listing_id = db.Column(db.Integer)
    read = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    context_listing_a_id = db.Column(db.Integer)
    context_listing_b_id = db.Column(db.Integer)


class Message(db.Model):
    __tablename__ = "message"

    id = db.Column(db.Integer, primary_key=True)
    sender_id = db.Column(db.Integer, nullable=False)
    receiver_id = db.Column(db.Integer, nullable=False)
    body = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    read_at = db.Column(db.DateTime)
    context_listing_a_id = db.Column(db.Integer)
    context_listing_b_id = db.Column(db.Integer)
    hidden_by_sender = db.Column(db.Boolean, nullable=False, server_default=db.text("false"))
    hidden_by_receiver = db.Column(db.Boolean, nullable=False, server_default=db.text("false"))
    deleted_for_all = db.Column(db.Boolean, nullable=False, server_default=db.text("false"))


class Setting(db.Model):
    __tablename__ = "setting"

    id = db.Column(db.Integer, primary_key=True)
    commission = db.Column(db.Float, default=5.0)


class PasswordResetRequest(db.Model):
    __tablename__ = "password_reset_request"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    requested_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    approved_at = db.Column(db.DateTime)
    expires_at = db.Column(db.DateTime)
    token_hash = db.Column(db.String(64))
    pin_attempts = db.Column(db.Integer, nullable=False, default=0, server_default='0')
    used_at = db.Column(db.DateTime)
    user = db.relationship("User")


class PushSubscription(db.Model):
    __tablename__ = "push_subscription"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    endpoint = db.Column(db.Text, nullable=False, unique=True)
    p256dh = db.Column(db.Text, nullable=False)
    auth = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)


class InventoryAccess(db.Model):
    __tablename__ = "inventory_access"
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), primary_key=True)
    granted_by = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    granted_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)


class InventoryProduct(db.Model):
    __tablename__ = "inventory_product"
    id = db.Column(db.Integer, primary_key=True)
    owner_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    name = db.Column(db.String(120), nullable=False)
    unit = db.Column(db.String(20), nullable=False)
    quantity = db.Column(db.Numeric(16, 3), nullable=False, server_default="0")
    average_cost = db.Column(db.Numeric(16, 4), nullable=False, server_default="0")
    sale_price = db.Column(db.Numeric(16, 2), nullable=False, server_default="0")
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)


class InventoryMovement(db.Model):
    __tablename__ = "inventory_movement"
    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, db.ForeignKey("inventory_product.id"), nullable=False, index=True)
    owner_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    actor_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    kind = db.Column(db.String(16), nullable=False)
    quantity = db.Column(db.Numeric(16, 3), nullable=False)
    unit_cost = db.Column(db.Numeric(16, 4), nullable=False)
    unit_price = db.Column(db.Numeric(16, 2))
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

# New tables are additive: existing listings and inventory rows are not rewritten.
class ListingCategory(db.Model):
    __tablename__ = "listing_category"
    __table_args__ = (db.CheckConstraint("name IN ('Alimentos','Bebidas','Higiene','Hogar')",name="valid_listing_category"),)
    listing_id = db.Column(db.Integer, db.ForeignKey("listing.id", ondelete="CASCADE"), primary_key=True)
    name = db.Column(db.String(20), nullable=False, index=True)


class InventoryListingLink(db.Model):
    __tablename__ = "inventory_listing_link"
    listing_id = db.Column(db.Integer, db.ForeignKey("listing.id", ondelete="CASCADE"), primary_key=True)
    product_id = db.Column(db.Integer, db.ForeignKey("inventory_product.id", ondelete="CASCADE"), nullable=False, unique=True)
    product = db.relationship("InventoryProduct")

# New PostgreSQL tables are server-only by default. Existing hosted tables are
# protected by the recorded Supabase migration, not altered on every startup.
for table in db.metadata.tables.values():
    event.listen(table, "after_create",
                 DDL("ALTER TABLE %(fullname)s ENABLE ROW LEVEL SECURITY").execute_if(dialect="postgresql"))
