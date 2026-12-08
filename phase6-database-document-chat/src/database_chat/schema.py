ALLOWED_TABLES = {
    "oc_customer", "oc_address", "oc_category", "oc_product",
    "oc_product_description", "oc_product_to_category", "oc_order",
    "oc_order_product",
}

SCHEMA_DESCRIPTION = '''
Tables and relationships:
oc_customer(customer_id PK, firstname, lastname, email, telephone, status, date_added)
oc_address(address_id PK, customer_id FK -> oc_customer.customer_id, city, postcode, country, address_1)
oc_category(category_id PK, parent_id self-FK -> oc_category.category_id, name, description)
oc_product(product_id PK, model, sku, price, quantity, status, date_added)
oc_product_description(product_id PK/FK -> oc_product.product_id, name, description, language_code)
oc_product_to_category(product_id FK -> oc_product.product_id, category_id FK -> oc_category.category_id,
                       composite PK(product_id, category_id))
oc_order(order_id PK, customer_id FK -> oc_customer.customer_id, firstname, lastname, email,
         total, order_status, date_added)
oc_order_product(order_product_id PK, order_id FK -> oc_order.order_id,
                 product_id FK -> oc_product.product_id, name, quantity, price, total)

Useful joins:
customer -> orders: oc_customer.customer_id = oc_order.customer_id
customer -> address: oc_customer.customer_id = oc_address.customer_id
order -> order lines: oc_order.order_id = oc_order_product.order_id
order line -> product: oc_order_product.product_id = oc_product.product_id
product -> description: oc_product.product_id = oc_product_description.product_id
product -> category bridge -> category:
  oc_product.product_id = oc_product_to_category.product_id
  oc_product_to_category.category_id = oc_category.category_id
'''
