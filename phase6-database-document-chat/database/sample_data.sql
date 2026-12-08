INSERT INTO oc_customer (customer_id, firstname, lastname, email, telephone, status) VALUES
(1, 'Aarav', 'Shah', 'aarav@example.com', '+91-9876500001', TRUE),
(2, 'Diya', 'Patel', 'diya@example.com', '+91-9876500002', TRUE),
(3, 'Kabir', 'Mehta', 'kabir@example.com', '+91-9876500003', TRUE),
(4, 'Anaya', 'Desai', 'anaya@example.com', '+91-9876500004', TRUE)
ON CONFLICT (customer_id) DO NOTHING;

INSERT INTO oc_address (address_id, customer_id, firstname, lastname, city, postcode, country, address_1) VALUES
(1, 1, 'Aarav', 'Shah', 'Ahmedabad', '380015', 'India', 'Satellite Road'),
(2, 2, 'Diya', 'Patel', 'Ahmedabad', '380009', 'India', 'Navrangpura'),
(3, 3, 'Kabir', 'Mehta', 'Vadodara', '390007', 'India', 'Alkapuri'),
(4, 4, 'Anaya', 'Desai', 'Surat', '395007', 'India', 'Adajan')
ON CONFLICT (address_id) DO NOTHING;

INSERT INTO oc_category (category_id, parent_id, name, description) VALUES
(1, NULL, 'Electronics', 'Electronic devices and accessories'),
(2, NULL, 'Home and Kitchen', 'Useful products for home'),
(3, 1, 'Accessories', 'Device accessories')
ON CONFLICT (category_id) DO NOTHING;

INSERT INTO oc_product (product_id, model, sku, price, quantity, status) VALUES
(1, 'PHONE-001', 'SKU-P001', 24999.00, 18, TRUE),
(2, 'HEAD-002', 'SKU-H002', 1999.00, 55, TRUE),
(3, 'MOUSE-003', 'SKU-M003', 799.00, 80, TRUE),
(4, 'LAMP-004', 'SKU-L004', 1299.00, 25, TRUE),
(5, 'KEY-005', 'SKU-K005', 1499.00, 0, TRUE)
ON CONFLICT (product_id) DO NOTHING;

INSERT INTO oc_product_description (product_id, name, description) VALUES
(1, 'Nova X Smartphone', 'A mid-range smartphone with 128GB storage.'),
(2, 'Studio Wireless Headphones', 'Over-ear wireless headphones with noise reduction.'),
(3, 'Ergo Optical Mouse', 'Ergonomic optical mouse for office use.'),
(4, 'Minimal Desk Lamp', 'Adjustable LED desk lamp.'),
(5, 'Compact Mechanical Keyboard', 'Compact mechanical keyboard for productivity.')
ON CONFLICT (product_id) DO NOTHING;

INSERT INTO oc_product_to_category (product_id, category_id) VALUES
(1, 1), (2, 3), (3, 3), (4, 2), (5, 3)
ON CONFLICT DO NOTHING;

INSERT INTO oc_order (order_id, customer_id, firstname, lastname, email, total, order_status, date_added) VALUES
(1001, 1, 'Aarav', 'Shah', 'aarav@example.com', 26998.00, 'Complete', NOW() - INTERVAL '12 days'),
(1002, 2, 'Diya', 'Patel', 'diya@example.com', 2798.00, 'Processing', NOW() - INTERVAL '8 days'),
(1003, 1, 'Aarav', 'Shah', 'aarav@example.com', 799.00, 'Complete', NOW() - INTERVAL '4 days'),
(1004, 3, 'Kabir', 'Mehta', 'kabir@example.com', 1499.00, 'Pending', NOW() - INTERVAL '2 days'),
(1005, 4, 'Anaya', 'Desai', 'anaya@example.com', 1999.00, 'Shipped', NOW() - INTERVAL '1 day')
ON CONFLICT (order_id) DO NOTHING;

INSERT INTO oc_order_product (order_product_id, order_id, product_id, name, quantity, price, total) VALUES
(1, 1001, 1, 'Nova X Smartphone', 1, 24999.00, 24999.00),
(2, 1001, 2, 'Studio Wireless Headphones', 1, 1999.00, 1999.00),
(3, 1002, 2, 'Studio Wireless Headphones', 1, 1999.00, 1999.00),
(4, 1002, 4, 'Minimal Desk Lamp', 1, 799.00, 799.00),
(5, 1003, 3, 'Ergo Optical Mouse', 1, 799.00, 799.00),
(6, 1004, 5, 'Compact Mechanical Keyboard', 1, 1499.00, 1499.00),
(7, 1005, 2, 'Studio Wireless Headphones', 1, 1999.00, 1999.00)
ON CONFLICT (order_product_id) DO NOTHING;

-- Keep identity sequences aligned after explicit demo IDs.
SELECT setval(pg_get_serial_sequence('oc_customer', 'customer_id'), COALESCE((SELECT MAX(customer_id) FROM oc_customer), 1));
SELECT setval(pg_get_serial_sequence('oc_address', 'address_id'), COALESCE((SELECT MAX(address_id) FROM oc_address), 1));
SELECT setval(pg_get_serial_sequence('oc_category', 'category_id'), COALESCE((SELECT MAX(category_id) FROM oc_category), 1));
SELECT setval(pg_get_serial_sequence('oc_product', 'product_id'), COALESCE((SELECT MAX(product_id) FROM oc_product), 1));
SELECT setval(pg_get_serial_sequence('oc_order', 'order_id'), COALESCE((SELECT MAX(order_id) FROM oc_order), 1));
SELECT setval(pg_get_serial_sequence('oc_order_product', 'order_product_id'), COALESCE((SELECT MAX(order_product_id) FROM oc_order_product), 1));
