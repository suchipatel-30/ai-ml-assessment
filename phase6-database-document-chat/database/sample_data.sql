-- Sample data: 12 customers, 14 products, 22 orders, reviews, coupons and wishlists. Safe to re-run.

INSERT INTO oc_customer (customer_id, firstname, lastname, email, telephone, status, date_added) VALUES
(1, 'Aarav', 'Shah', 'aarav@example.com', '+91-9876500001', TRUE, NOW() - INTERVAL '120 days'),
(2, 'Diya', 'Patel', 'diya@example.com', '+91-9876500002', TRUE, NOW() - INTERVAL '110 days'),
(3, 'Kabir', 'Mehta', 'kabir@example.com', '+91-9876500003', TRUE, NOW() - INTERVAL '95 days'),
(4, 'Anaya', 'Desai', 'anaya@example.com', '+91-9876500004', TRUE, NOW() - INTERVAL '80 days'),
(5, 'Rohan', 'Joshi', 'rohan@example.com', '+91-9876500005', TRUE, NOW() - INTERVAL '75 days'),
(6, 'Ishita', 'Verma', 'ishita@example.com', '+91-9876500006', TRUE, NOW() - INTERVAL '60 days'),
(7, 'Vihaan', 'Reddy', 'vihaan@example.com', '+91-9876500007', TRUE, NOW() - INTERVAL '55 days'),
(8, 'Meera', 'Nair', 'meera@example.com', '+91-9876500008', TRUE, NOW() - INTERVAL '45 days'),
(9, 'Arjun', 'Singh', 'arjun@example.com', '+91-9876500009', TRUE, NOW() - INTERVAL '40 days'),
(10, 'Sneha', 'Kulkarni', 'sneha@example.com', '+91-9876500010', FALSE, NOW() - INTERVAL '70 days'),
(11, 'Dev', 'Trivedi', 'dev@example.com', '+91-9876500011', TRUE, NOW() - INTERVAL '30 days'),
(12, 'Priya', 'Iyer', 'priya@example.com', '+91-9876500012', FALSE, NOW() - INTERVAL '25 days')
ON CONFLICT (customer_id) DO NOTHING;

INSERT INTO oc_address (address_id, customer_id, firstname, lastname, city, postcode, country, address_1) VALUES
(1, 1, 'Aarav', 'Shah', 'Ahmedabad', '380015', 'India', 'Satellite Road'),
(2, 2, 'Diya', 'Patel', 'Ahmedabad', '380009', 'India', 'Navrangpura'),
(3, 3, 'Kabir', 'Mehta', 'Vadodara', '390007', 'India', 'Alkapuri'),
(4, 4, 'Anaya', 'Desai', 'Surat', '395007', 'India', 'Adajan'),
(5, 5, 'Rohan', 'Joshi', 'Rajkot', '360001', 'India', 'Kalawad Road'),
(6, 6, 'Ishita', 'Verma', 'Mumbai', '400050', 'India', 'Bandra West'),
(7, 7, 'Vihaan', 'Reddy', 'Bengaluru', '560034', 'India', 'Koramangala'),
(8, 8, 'Meera', 'Nair', 'Pune', '411045', 'India', 'Baner'),
(9, 9, 'Arjun', 'Singh', 'Delhi', '110016', 'India', 'Hauz Khas'),
(10, 10, 'Sneha', 'Kulkarni', 'Pune', '411001', 'India', 'Camp'),
(11, 11, 'Dev', 'Trivedi', 'Ahmedabad', '380054', 'India', 'Bodakdev'),
(12, 12, 'Priya', 'Iyer', 'Chennai', '600020', 'India', 'Adyar'),
(13, 1, 'Aarav', 'Shah', 'Mumbai', '400021', 'India', 'Nariman Point')
ON CONFLICT (address_id) DO NOTHING;

INSERT INTO oc_category (category_id, parent_id, name, description) VALUES
(1, NULL, 'Electronics', 'Electronic devices and accessories'),
(2, NULL, 'Home and Kitchen', 'Useful products for home'),
(3, 1, 'Accessories', 'Device accessories'),
(4, 1, 'Audio', 'Headphones and speakers'),
(5, 1, 'Mobiles', 'Smartphones'),
(6, 2, 'Kitchen Appliances', 'Appliances for the kitchen'),
(7, 2, 'Furniture', 'Home and office furniture')
ON CONFLICT (category_id) DO NOTHING;

INSERT INTO oc_manufacturer (manufacturer_id, name) VALUES
(1, 'Nova Mobile'),
(2, 'SoundWave'),
(3, 'ErgoTech'),
(4, 'LumaHome'),
(5, 'KeyCraft'),
(6, 'ChefMate'),
(7, 'UrbanNest')
ON CONFLICT (manufacturer_id) DO NOTHING;

INSERT INTO oc_product (product_id, manufacturer_id, model, sku, price, quantity, status, date_added) VALUES
(1, 1, 'PHONE-001', 'SKU-P001', 24999.00, 18, TRUE, NOW() - INTERVAL '150 days'),
(2, 2, 'HEAD-002', 'SKU-H002', 1999.00, 55, TRUE, NOW() - INTERVAL '140 days'),
(3, 3, 'MOUSE-003', 'SKU-M003', 799.00, 80, TRUE, NOW() - INTERVAL '140 days'),
(4, 4, 'LAMP-004', 'SKU-L004', 1299.00, 25, TRUE, NOW() - INTERVAL '130 days'),
(5, 5, 'KEY-005', 'SKU-K005', 1499.00, 0, TRUE, NOW() - INTERVAL '130 days'),
(6, 1, 'WATCH-006', 'SKU-W006', 4999.00, 12, TRUE, NOW() - INTERVAL '100 days'),
(7, 2, 'SPKR-007', 'SKU-S007', 2499.00, 6, TRUE, NOW() - INTERVAL '100 days'),
(8, 6, 'KETL-008', 'SKU-K008', 999.00, 40, TRUE, NOW() - INTERVAL '90 days'),
(9, 6, 'MIXR-009', 'SKU-X009', 3499.00, 9, TRUE, NOW() - INTERVAL '90 days'),
(10, 7, 'CHAIR-010', 'SKU-C010', 7999.00, 0, TRUE, NOW() - INTERVAL '80 days'),
(11, 1, 'CHRG-011', 'SKU-G011', 899.00, 120, TRUE, NOW() - INTERVAL '70 days'),
(12, 3, 'STND-012', 'SKU-T012', 1199.00, 33, TRUE, NOW() - INTERVAL '70 days'),
(13, 6, 'AIRF-013', 'SKU-A013', 5999.00, 14, TRUE, NOW() - INTERVAL '60 days'),
(14, 1, 'PHONE-014', 'SKU-P014', 11999.00, 0, FALSE, NOW() - INTERVAL '200 days')
ON CONFLICT (product_id) DO NOTHING;

INSERT INTO oc_product_description (product_id, name, description) VALUES
(1, 'Nova X Smartphone', 'A mid-range smartphone with 128GB storage.'),
(2, 'Studio Wireless Headphones', 'Over-ear wireless headphones with noise reduction.'),
(3, 'Ergo Optical Mouse', 'Ergonomic optical mouse for office use.'),
(4, 'Minimal Desk Lamp', 'Adjustable LED desk lamp.'),
(5, 'Compact Mechanical Keyboard', 'Compact mechanical keyboard for productivity.'),
(6, 'Pulse Smart Watch', 'Fitness smart watch with heart-rate tracking.'),
(7, 'Boom Bluetooth Speaker', 'Portable waterproof Bluetooth speaker.'),
(8, 'Electric Kettle 1.5L', 'Stainless steel electric kettle.'),
(9, 'Power Mixer Grinder', '750W mixer grinder with three jars.'),
(10, 'Ergonomic Office Chair', 'Mesh back chair with lumbar support.'),
(11, 'USB-C Fast Charger 65W', 'Compact 65W fast charger.'),
(12, 'Aluminium Laptop Stand', 'Foldable aluminium laptop stand.'),
(13, 'Digital Air Fryer', '4L air fryer with digital controls.'),
(14, 'Nova Lite Smartphone', 'Discontinued budget smartphone.')
ON CONFLICT (product_id) DO NOTHING;

INSERT INTO oc_product_to_category (product_id, category_id) VALUES
(1, 1), (1, 5), (2, 3), (2, 4), (3, 3), (4, 2), (5, 3), (6, 1), (7, 4), (8, 6), (9, 6), (10, 7), (11, 3), (12, 3), (13, 6), (14, 5)
ON CONFLICT DO NOTHING;

INSERT INTO oc_coupon (coupon_id, code, discount, discount_type, date_end, status) VALUES
(1, 'WELCOME10', 10, 'P', CURRENT_DATE + 60, TRUE),
(2, 'FESTIVE500', 500, 'F', CURRENT_DATE + 30, TRUE),
(3, 'SUMMER15', 15, 'P', CURRENT_DATE - 90, FALSE)
ON CONFLICT (coupon_id) DO NOTHING;

INSERT INTO oc_order (order_id, customer_id, coupon_id, firstname, lastname, email, total, order_status, payment_method, date_added) VALUES
(1001, 1, NULL, 'Aarav', 'Shah', 'aarav@example.com', 26998.00, 'Complete', 'UPI', NOW() - INTERVAL '12 days'),
(1002, 2, NULL, 'Diya', 'Patel', 'diya@example.com', 3298.00, 'Processing', 'Card', NOW() - INTERVAL '8 days'),
(1003, 1, NULL, 'Aarav', 'Shah', 'aarav@example.com', 799.00, 'Complete', 'UPI', NOW() - INTERVAL '4 days'),
(1004, 3, NULL, 'Kabir', 'Mehta', 'kabir@example.com', 1499.00, 'Pending', 'COD', NOW() - INTERVAL '2 days'),
(1005, 4, NULL, 'Anaya', 'Desai', 'anaya@example.com', 1999.00, 'Shipped', 'Card', NOW() - INTERVAL '1 days'),
(1006, 5, 1, 'Rohan', 'Joshi', 'rohan@example.com', 6117.30, 'Complete', 'UPI', NOW() - INTERVAL '30 days'),
(1007, 6, NULL, 'Ishita', 'Verma', 'ishita@example.com', 5999.00, 'Complete', 'NetBanking', NOW() - INTERVAL '25 days'),
(1008, 7, NULL, 'Vihaan', 'Reddy', 'vihaan@example.com', 7999.00, 'Canceled', 'Card', NOW() - INTERVAL '22 days'),
(1009, 8, 2, 'Meera', 'Nair', 'meera@example.com', 4997.00, 'Complete', 'UPI', NOW() - INTERVAL '18 days'),
(1010, 9, NULL, 'Arjun', 'Singh', 'arjun@example.com', 25898.00, 'Shipped', 'Card', NOW() - INTERVAL '15 days'),
(1011, 11, NULL, 'Dev', 'Trivedi', 'dev@example.com', 4998.00, 'Complete', 'COD', NOW() - INTERVAL '10 days'),
(1012, 2, 1, 'Diya', 'Patel', 'diya@example.com', 1798.20, 'Complete', 'UPI', NOW() - INTERVAL '9 days'),
(1013, 5, NULL, 'Rohan', 'Joshi', 'rohan@example.com', 2598.00, 'Processing', 'Card', NOW() - INTERVAL '6 days'),
(1014, 6, NULL, 'Ishita', 'Verma', 'ishita@example.com', 4999.00, 'Pending', 'UPI', NOW() - INTERVAL '5 days'),
(1015, 1, NULL, 'Aarav', 'Shah', 'aarav@example.com', 6998.00, 'Shipped', 'Card', NOW() - INTERVAL '3 days'),
(1016, 9, 2, 'Arjun', 'Singh', 'arjun@example.com', 3498.00, 'Pending', 'NetBanking', NOW() - INTERVAL '3 days'),
(1017, 4, NULL, 'Anaya', 'Desai', 'anaya@example.com', 3896.00, 'Processing', 'UPI', NOW() - INTERVAL '2 days'),
(1018, 11, NULL, 'Dev', 'Trivedi', 'dev@example.com', 3499.00, 'Pending', 'COD', NOW() - INTERVAL '1 days'),
(1019, 8, NULL, 'Meera', 'Nair', 'meera@example.com', 1598.00, 'Pending', 'UPI', NOW() - INTERVAL '0 days'),
(1020, 3, NULL, 'Kabir', 'Mehta', 'kabir@example.com', 24999.00, 'Complete', 'Card', NOW() - INTERVAL '40 days'),
(1021, 10, NULL, 'Sneha', 'Kulkarni', 'sneha@example.com', 2499.00, 'Canceled', 'UPI', NOW() - INTERVAL '50 days'),
(1022, 7, 1, 'Vihaan', 'Reddy', 'vihaan@example.com', 5578.20, 'Complete', 'Card', NOW() - INTERVAL '35 days')
ON CONFLICT (order_id) DO NOTHING;

INSERT INTO oc_order_product (order_product_id, order_id, product_id, name, quantity, price, total) VALUES
(1, 1001, 1, 'Nova X Smartphone', 1, 24999.00, 24999.00),
(2, 1001, 2, 'Studio Wireless Headphones', 1, 1999.00, 1999.00),
(3, 1002, 2, 'Studio Wireless Headphones', 1, 1999.00, 1999.00),
(4, 1002, 4, 'Minimal Desk Lamp', 1, 1299.00, 1299.00),
(5, 1003, 3, 'Ergo Optical Mouse', 1, 799.00, 799.00),
(6, 1004, 5, 'Compact Mechanical Keyboard', 1, 1499.00, 1499.00),
(7, 1005, 2, 'Studio Wireless Headphones', 1, 1999.00, 1999.00),
(8, 1006, 6, 'Pulse Smart Watch', 1, 4999.00, 4999.00),
(9, 1006, 11, 'USB-C Fast Charger 65W', 2, 899.00, 1798.00),
(10, 1007, 13, 'Digital Air Fryer', 1, 5999.00, 5999.00),
(11, 1008, 10, 'Ergonomic Office Chair', 1, 7999.00, 7999.00),
(12, 1009, 9, 'Power Mixer Grinder', 1, 3499.00, 3499.00),
(13, 1009, 8, 'Electric Kettle 1.5L', 2, 999.00, 1998.00),
(14, 1010, 1, 'Nova X Smartphone', 1, 24999.00, 24999.00),
(15, 1010, 11, 'USB-C Fast Charger 65W', 1, 899.00, 899.00),
(16, 1011, 7, 'Boom Bluetooth Speaker', 2, 2499.00, 4998.00),
(17, 1012, 12, 'Aluminium Laptop Stand', 1, 1199.00, 1199.00),
(18, 1012, 3, 'Ergo Optical Mouse', 1, 799.00, 799.00),
(19, 1013, 4, 'Minimal Desk Lamp', 2, 1299.00, 2598.00),
(20, 1014, 6, 'Pulse Smart Watch', 1, 4999.00, 4999.00),
(21, 1015, 13, 'Digital Air Fryer', 1, 5999.00, 5999.00),
(22, 1015, 8, 'Electric Kettle 1.5L', 1, 999.00, 999.00),
(23, 1016, 2, 'Studio Wireless Headphones', 2, 1999.00, 3998.00),
(24, 1017, 11, 'USB-C Fast Charger 65W', 3, 899.00, 2697.00),
(25, 1017, 12, 'Aluminium Laptop Stand', 1, 1199.00, 1199.00),
(26, 1018, 9, 'Power Mixer Grinder', 1, 3499.00, 3499.00),
(27, 1019, 3, 'Ergo Optical Mouse', 2, 799.00, 1598.00),
(28, 1020, 1, 'Nova X Smartphone', 1, 24999.00, 24999.00),
(29, 1021, 7, 'Boom Bluetooth Speaker', 1, 2499.00, 2499.00),
(30, 1022, 6, 'Pulse Smart Watch', 1, 4999.00, 4999.00),
(31, 1022, 12, 'Aluminium Laptop Stand', 1, 1199.00, 1199.00)
ON CONFLICT (order_product_id) DO NOTHING;

INSERT INTO oc_order_history (order_history_id, order_id, order_status, comment, date_added) VALUES
(1, 1001, 'Pending', 'Order status changed to Pending', NOW() - INTERVAL '12 days'),
(2, 1001, 'Processing', 'Order status changed to Processing', NOW() - INTERVAL '11 days'),
(3, 1001, 'Shipped', 'Order status changed to Shipped', NOW() - INTERVAL '10 days'),
(4, 1001, 'Complete', 'Order status changed to Complete', NOW() - INTERVAL '9 days'),
(5, 1002, 'Pending', 'Order status changed to Pending', NOW() - INTERVAL '8 days'),
(6, 1002, 'Processing', 'Order status changed to Processing', NOW() - INTERVAL '7 days'),
(7, 1003, 'Pending', 'Order status changed to Pending', NOW() - INTERVAL '4 days'),
(8, 1003, 'Processing', 'Order status changed to Processing', NOW() - INTERVAL '3 days'),
(9, 1003, 'Shipped', 'Order status changed to Shipped', NOW() - INTERVAL '2 days'),
(10, 1003, 'Complete', 'Order status changed to Complete', NOW() - INTERVAL '1 days'),
(11, 1004, 'Pending', 'Order status changed to Pending', NOW() - INTERVAL '2 days'),
(12, 1005, 'Pending', 'Order status changed to Pending', NOW() - INTERVAL '1 days'),
(13, 1005, 'Processing', 'Order status changed to Processing', NOW() - INTERVAL '0 days'),
(14, 1005, 'Shipped', 'Order status changed to Shipped', NOW() - INTERVAL '0 days'),
(15, 1006, 'Pending', 'Order status changed to Pending', NOW() - INTERVAL '30 days'),
(16, 1006, 'Processing', 'Order status changed to Processing', NOW() - INTERVAL '29 days'),
(17, 1006, 'Shipped', 'Order status changed to Shipped', NOW() - INTERVAL '28 days'),
(18, 1006, 'Complete', 'Order status changed to Complete', NOW() - INTERVAL '27 days'),
(19, 1007, 'Pending', 'Order status changed to Pending', NOW() - INTERVAL '25 days'),
(20, 1007, 'Processing', 'Order status changed to Processing', NOW() - INTERVAL '24 days'),
(21, 1007, 'Shipped', 'Order status changed to Shipped', NOW() - INTERVAL '23 days'),
(22, 1007, 'Complete', 'Order status changed to Complete', NOW() - INTERVAL '22 days'),
(23, 1008, 'Pending', 'Order status changed to Pending', NOW() - INTERVAL '22 days'),
(24, 1008, 'Canceled', 'Order status changed to Canceled', NOW() - INTERVAL '21 days'),
(25, 1009, 'Pending', 'Order status changed to Pending', NOW() - INTERVAL '18 days'),
(26, 1009, 'Processing', 'Order status changed to Processing', NOW() - INTERVAL '17 days'),
(27, 1009, 'Shipped', 'Order status changed to Shipped', NOW() - INTERVAL '16 days'),
(28, 1009, 'Complete', 'Order status changed to Complete', NOW() - INTERVAL '15 days'),
(29, 1010, 'Pending', 'Order status changed to Pending', NOW() - INTERVAL '15 days'),
(30, 1010, 'Processing', 'Order status changed to Processing', NOW() - INTERVAL '14 days'),
(31, 1010, 'Shipped', 'Order status changed to Shipped', NOW() - INTERVAL '13 days'),
(32, 1011, 'Pending', 'Order status changed to Pending', NOW() - INTERVAL '10 days'),
(33, 1011, 'Processing', 'Order status changed to Processing', NOW() - INTERVAL '9 days'),
(34, 1011, 'Shipped', 'Order status changed to Shipped', NOW() - INTERVAL '8 days'),
(35, 1011, 'Complete', 'Order status changed to Complete', NOW() - INTERVAL '7 days'),
(36, 1012, 'Pending', 'Order status changed to Pending', NOW() - INTERVAL '9 days'),
(37, 1012, 'Processing', 'Order status changed to Processing', NOW() - INTERVAL '8 days'),
(38, 1012, 'Shipped', 'Order status changed to Shipped', NOW() - INTERVAL '7 days'),
(39, 1012, 'Complete', 'Order status changed to Complete', NOW() - INTERVAL '6 days'),
(40, 1013, 'Pending', 'Order status changed to Pending', NOW() - INTERVAL '6 days'),
(41, 1013, 'Processing', 'Order status changed to Processing', NOW() - INTERVAL '5 days'),
(42, 1014, 'Pending', 'Order status changed to Pending', NOW() - INTERVAL '5 days'),
(43, 1015, 'Pending', 'Order status changed to Pending', NOW() - INTERVAL '3 days'),
(44, 1015, 'Processing', 'Order status changed to Processing', NOW() - INTERVAL '2 days'),
(45, 1015, 'Shipped', 'Order status changed to Shipped', NOW() - INTERVAL '1 days'),
(46, 1016, 'Pending', 'Order status changed to Pending', NOW() - INTERVAL '3 days'),
(47, 1017, 'Pending', 'Order status changed to Pending', NOW() - INTERVAL '2 days'),
(48, 1017, 'Processing', 'Order status changed to Processing', NOW() - INTERVAL '1 days'),
(49, 1018, 'Pending', 'Order status changed to Pending', NOW() - INTERVAL '1 days'),
(50, 1019, 'Pending', 'Order status changed to Pending', NOW() - INTERVAL '0 days'),
(51, 1020, 'Pending', 'Order status changed to Pending', NOW() - INTERVAL '40 days'),
(52, 1020, 'Processing', 'Order status changed to Processing', NOW() - INTERVAL '39 days'),
(53, 1020, 'Shipped', 'Order status changed to Shipped', NOW() - INTERVAL '38 days'),
(54, 1020, 'Complete', 'Order status changed to Complete', NOW() - INTERVAL '37 days'),
(55, 1021, 'Pending', 'Order status changed to Pending', NOW() - INTERVAL '50 days'),
(56, 1021, 'Canceled', 'Order status changed to Canceled', NOW() - INTERVAL '49 days'),
(57, 1022, 'Pending', 'Order status changed to Pending', NOW() - INTERVAL '35 days'),
(58, 1022, 'Processing', 'Order status changed to Processing', NOW() - INTERVAL '34 days'),
(59, 1022, 'Shipped', 'Order status changed to Shipped', NOW() - INTERVAL '33 days'),
(60, 1022, 'Complete', 'Order status changed to Complete', NOW() - INTERVAL '32 days')
ON CONFLICT (order_history_id) DO NOTHING;

INSERT INTO oc_review (review_id, product_id, customer_id, rating, text, date_added) VALUES
(1, 1, 1, 5, 'Excellent phone, the battery lasts all day.', NOW() - INTERVAL '10 days'),
(2, 1, 3, 4, 'Good value for the price.', NOW() - INTERVAL '30 days'),
(3, 2, 1, 4, 'Great sound, slightly tight on the ears.', NOW() - INTERVAL '8 days'),
(4, 2, 2, 5, 'Noise reduction is impressive.', NOW() - INTERVAL '6 days'),
(5, 3, 1, 4, 'Comfortable for long office days.', NOW() - INTERVAL '3 days'),
(6, 6, 5, 5, 'Accurate heart-rate tracking.', NOW() - INTERVAL '20 days'),
(7, 6, 7, 4, 'Nice display, battery could be better.', NOW() - INTERVAL '20 days'),
(8, 13, 6, 5, 'Cooks evenly, very easy to clean.', NOW() - INTERVAL '18 days'),
(9, 9, 8, 3, 'Works well but a bit noisy.', NOW() - INTERVAL '12 days'),
(10, 8, 8, 4, 'Boils fast.', NOW() - INTERVAL '12 days'),
(11, 7, 11, 4, 'Loud and clear for its size.', NOW() - INTERVAL '5 days'),
(12, 12, 2, 5, 'Sturdy and folds flat.', NOW() - INTERVAL '5 days'),
(13, 11, 5, 4, 'Charges my laptop and phone quickly.', NOW() - INTERVAL '22 days'),
(14, 4, 2, 3, 'Light is fine, the stand feels flimsy.', NOW() - INTERVAL '4 days')
ON CONFLICT (review_id) DO NOTHING;

INSERT INTO oc_wishlist (customer_id, product_id) VALUES
(1, 2), (1, 4), (6, 1), (6, 8), (13, 2), (13, 3), (10, 1), (2, 9), (9, 5), (12, 11)
ON CONFLICT DO NOTHING;

-- Keep identity sequences aligned after explicit demo IDs.
SELECT setval(pg_get_serial_sequence('oc_customer', 'customer_id'), COALESCE((SELECT MAX(customer_id) FROM oc_customer), 1));
SELECT setval(pg_get_serial_sequence('oc_address', 'address_id'), COALESCE((SELECT MAX(address_id) FROM oc_address), 1));
SELECT setval(pg_get_serial_sequence('oc_category', 'category_id'), COALESCE((SELECT MAX(category_id) FROM oc_category), 1));
SELECT setval(pg_get_serial_sequence('oc_manufacturer', 'manufacturer_id'), COALESCE((SELECT MAX(manufacturer_id) FROM oc_manufacturer), 1));
SELECT setval(pg_get_serial_sequence('oc_product', 'product_id'), COALESCE((SELECT MAX(product_id) FROM oc_product), 1));
SELECT setval(pg_get_serial_sequence('oc_coupon', 'coupon_id'), COALESCE((SELECT MAX(coupon_id) FROM oc_coupon), 1));
SELECT setval(pg_get_serial_sequence('oc_order', 'order_id'), COALESCE((SELECT MAX(order_id) FROM oc_order), 1));
SELECT setval(pg_get_serial_sequence('oc_order_product', 'order_product_id'), COALESCE((SELECT MAX(order_product_id) FROM oc_order_product), 1));
SELECT setval(pg_get_serial_sequence('oc_order_history', 'order_history_id'), COALESCE((SELECT MAX(order_history_id) FROM oc_order_history), 1));
SELECT setval(pg_get_serial_sequence('oc_review', 'review_id'), COALESCE((SELECT MAX(review_id) FROM oc_review), 1));
