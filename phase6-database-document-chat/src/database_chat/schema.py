ALLOWED_TABLES = {
    "oc_customer", "oc_address", "oc_category", "oc_product",
    "oc_product_description", "oc_product_to_category", "oc_order",
    "oc_order_product", "oc_manufacturer", "oc_review", "oc_coupon",
    "oc_order_history", "oc_wishlist",
}

SCHEMA_DESCRIPTION = '''
Tables and relationships (PostgreSQL, schema public):
oc_customer(customer_id PK, firstname, lastname, email, telephone, status BOOLEAN, date_added)
oc_address(address_id PK, customer_id FK -> oc_customer, city, postcode, country, address_1)
oc_category(category_id PK, parent_id self-FK -> oc_category.category_id, name, description)
oc_manufacturer(manufacturer_id PK, name)
oc_product(product_id PK, manufacturer_id FK -> oc_manufacturer, model, sku, price, quantity, status BOOLEAN, date_added)
oc_product_description(product_id PK/FK -> oc_product, name, description, language_code)
oc_product_to_category(product_id FK -> oc_product, category_id FK -> oc_category, PK(product_id, category_id))
oc_coupon(coupon_id PK, code, discount, discount_type 'P'=percent or 'F'=fixed amount, date_end, status BOOLEAN)
oc_order(order_id PK, customer_id FK -> oc_customer, coupon_id FK -> oc_coupon (nullable), firstname, lastname, email,
         total, order_status, payment_method, date_added)
oc_order_product(order_product_id PK, order_id FK -> oc_order, product_id FK -> oc_product, name, quantity, price, total)
oc_order_history(order_history_id PK, order_id FK -> oc_order, order_status, comment, date_added)
oc_review(review_id PK, product_id FK -> oc_product, customer_id FK -> oc_customer, rating 1-5, text, date_added)
oc_wishlist(customer_id FK -> oc_customer, product_id FK -> oc_product, date_added, PK(customer_id, product_id))

Useful joins:
customer -> orders: oc_customer.customer_id = oc_order.customer_id
customer -> address: oc_customer.customer_id = oc_address.customer_id
order -> order lines: oc_order.order_id = oc_order_product.order_id
order -> history: oc_order.order_id = oc_order_history.order_id
order -> coupon: oc_order.coupon_id = oc_coupon.coupon_id
order line -> product: oc_order_product.product_id = oc_product.product_id
product -> name/description: oc_product.product_id = oc_product_description.product_id
product -> brand: oc_product.manufacturer_id = oc_manufacturer.manufacturer_id
product -> reviews: oc_product.product_id = oc_review.product_id
product -> category: oc_product.product_id = oc_product_to_category.product_id
                     AND oc_product_to_category.category_id = oc_category.category_id

Facts about the data:
- Money is in Indian Rupees (INR).
- oc_order.order_status is one of: 'Pending', 'Processing', 'Shipped', 'Complete', 'Canceled'.
- oc_order.payment_method is one of: 'UPI', 'Card', 'NetBanking', 'COD'.
- The product NAME is in oc_product_description.name (oc_product has no name column).
- Boolean status columns use TRUE / FALSE.
- Use ILIKE for text searches on names and cities.
- Revenue should normally exclude orders with order_status = 'Canceled'.
'''
