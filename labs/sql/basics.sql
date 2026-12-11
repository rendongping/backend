CREATE DATABASE IF NOT EXISTS manual_lab
  DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
USE manual_lab;

DROP TABLE IF EXISTS orders;
DROP TABLE IF EXISTS users;

CREATE TABLE users (
  id BIGINT PRIMARY KEY AUTO_INCREMENT,
  name VARCHAR(50) NOT NULL,
  city VARCHAR(50) NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE = InnoDB;

CREATE TABLE orders (
  id BIGINT PRIMARY KEY AUTO_INCREMENT,
  user_id BIGINT NOT NULL,
  amount DECIMAL(10, 2) NOT NULL,
  status VARCHAR(20) NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_orders_user FOREIGN KEY (user_id) REFERENCES users(id),
  CONSTRAINT uk_orders_id_user UNIQUE KEY (id, user_id)
) ENGINE = InnoDB;

INSERT INTO users(name, city) VALUES
  ('Ada', '杭州'), ('Grace', NULL), ('Linus', '上海');

INSERT INTO orders(user_id, amount, status) VALUES
  (1, 100.00, 'PAID'),
  (1, 50.00, 'CREATED'),
  (3, 200.00, 'PAID');

SELECT u.id, u.name, COALESCE(SUM(o.amount), 0) AS paid_amount
FROM users u
LEFT JOIN orders o ON o.user_id = u.id AND o.status = 'PAID'
GROUP BY u.id, u.name
ORDER BY u.id;

SELECT u.id, u.name
FROM users u
WHERE NOT EXISTS (SELECT 1 FROM orders o WHERE o.user_id = u.id);

WITH paid AS (
  SELECT id, user_id, amount, created_at
  FROM orders
  WHERE status = 'PAID'
), ranked AS (
  SELECT user_id, amount, created_at,
         ROW_NUMBER() OVER (PARTITION BY user_id ORDER BY created_at DESC, id DESC) AS rn
  FROM paid
)
SELECT user_id, amount, created_at
FROM ranked
WHERE rn = 1;
