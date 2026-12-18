CREATE DATABASE IF NOT EXISTS tienda_lazo
    CHARACTER SET utf8mb4
    COLLATE utf8mb4_unicode_ci;

USE tienda_lazo;

CREATE TABLE IF NOT EXISTS users (
    id INT NOT NULL AUTO_INCREMENT,
    email VARCHAR(255) NOT NULL,
    full_name VARCHAR(120) NOT NULL,
    phone VARCHAR(20) NULL,
    hashed_password VARCHAR(255) NOT NULL,
    role ENUM('cliente', 'repartidor', 'admin', 'empleado') NOT NULL DEFAULT 'cliente',
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at DATETIME NOT NULL,
    PRIMARY KEY (id),
    UNIQUE KEY ix_users_email (email),
    KEY ix_users_role (role)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS password_reset_tokens (
    id INT NOT NULL AUTO_INCREMENT,
    user_id INT NOT NULL,
    token_hash VARCHAR(64) NOT NULL,
    expires_at DATETIME NOT NULL,
    used_at DATETIME NULL,
    created_at DATETIME NOT NULL,
    PRIMARY KEY (id),
    UNIQUE KEY ix_password_reset_tokens_token_hash (token_hash),
    KEY ix_password_reset_tokens_user_id (user_id),
    KEY ix_password_reset_tokens_expires_at (expires_at),
    CONSTRAINT fk_password_reset_tokens_user
        FOREIGN KEY (user_id) REFERENCES users (id)
        ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS categories (
    id INT NOT NULL AUTO_INCREMENT,
    name VARCHAR(80) NOT NULL,
    description VARCHAR(255) NULL,
    parent_id INT NULL,
    PRIMARY KEY (id),
    UNIQUE KEY ix_categories_name (name),
    KEY ix_categories_parent_id (parent_id),
    CONSTRAINT fk_categories_parent
        FOREIGN KEY (parent_id) REFERENCES categories (id) ON DELETE RESTRICT
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS products (
    id INT NOT NULL AUTO_INCREMENT,
    name VARCHAR(150) NOT NULL,
    description TEXT NULL,
    price DECIMAL(10, 2) NOT NULL,
    stock INT NOT NULL DEFAULT 0,
    image_url VARCHAR(500) NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    category_id INT NOT NULL,
    PRIMARY KEY (id),
    KEY ix_products_name (name),
    KEY ix_products_category_id (category_id),
    CONSTRAINT ck_product_stock CHECK (stock >= 0),
    CONSTRAINT ck_product_price CHECK (price > 0),
    CONSTRAINT fk_products_category
        FOREIGN KEY (category_id) REFERENCES categories (id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS orders (
    id INT NOT NULL AUTO_INCREMENT,
    customer_id INT NOT NULL,
    courier_id INT NULL,
    status ENUM(
        'pendiente',
        'confirmado',
        'preparando',
        'en_camino',
        'entregado',
        'cancelado'
    ) NOT NULL DEFAULT 'pendiente',
    delivery_address VARCHAR(255) NOT NULL,
    delivery_latitude DOUBLE NOT NULL,
    delivery_longitude DOUBLE NOT NULL,
    notes VARCHAR(300) NULL,
    requested_delivery_date DATE NULL,
    delivery_fee DECIMAL(10, 2) NOT NULL DEFAULT 0.00,
    total DECIMAL(10, 2) NOT NULL DEFAULT 0.00,
    created_at DATETIME NOT NULL,
    assigned_at DATETIME NULL,
    started_at DATETIME NULL,
    delivered_at DATETIME NULL,
    PRIMARY KEY (id),
    KEY ix_orders_customer_id (customer_id),
    KEY ix_orders_courier_id (courier_id),
    KEY ix_orders_status (status),
    KEY ix_orders_created_at (created_at),
    CONSTRAINT fk_orders_customer
        FOREIGN KEY (customer_id) REFERENCES users (id),
    CONSTRAINT fk_orders_courier
        FOREIGN KEY (courier_id) REFERENCES users (id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS delivery_routes (
    id INT NOT NULL AUTO_INCREMENT,
    name VARCHAR(80) NOT NULL,
    delivery_day ENUM('lunes', 'martes', 'miercoles', 'jueves', 'viernes', 'sabado', 'domingo') NOT NULL,
    PRIMARY KEY (id),
    UNIQUE KEY ix_delivery_routes_name (name)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS delivery_route_couriers (
    route_id INT NOT NULL,
    courier_id INT NOT NULL,
    PRIMARY KEY (route_id, courier_id),
    CONSTRAINT fk_delivery_route_couriers_route
        FOREIGN KEY (route_id) REFERENCES delivery_routes (id) ON DELETE CASCADE,
    CONSTRAINT fk_delivery_route_couriers_courier
        FOREIGN KEY (courier_id) REFERENCES users (id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS order_delivery_routes (
    order_id INT NOT NULL,
    route_id INT NOT NULL,
    PRIMARY KEY (order_id),
    KEY ix_order_delivery_routes_route_id (route_id),
    CONSTRAINT fk_order_delivery_routes_order
        FOREIGN KEY (order_id) REFERENCES orders (id) ON DELETE RESTRICT,
    CONSTRAINT fk_order_delivery_routes_route
        FOREIGN KEY (route_id) REFERENCES delivery_routes (id) ON DELETE RESTRICT
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS cart_items (
    id INT NOT NULL AUTO_INCREMENT,
    user_id INT NOT NULL,
    product_id INT NOT NULL,
    quantity INT NOT NULL,
    PRIMARY KEY (id),
    UNIQUE KEY uq_cart_user_product (user_id, product_id),
    KEY ix_cart_items_user_id (user_id),
    CONSTRAINT ck_cart_qty CHECK (quantity > 0),
    CONSTRAINT fk_cart_items_user
        FOREIGN KEY (user_id) REFERENCES users (id),
    CONSTRAINT fk_cart_items_product
        FOREIGN KEY (product_id) REFERENCES products (id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS order_items (
    id INT NOT NULL AUTO_INCREMENT,
    order_id INT NOT NULL,
    product_id INT NOT NULL,
    product_name VARCHAR(150) NOT NULL,
    unit_price DECIMAL(10, 2) NOT NULL,
    quantity INT NOT NULL,
    PRIMARY KEY (id),
    KEY ix_order_items_order_id (order_id),
    CONSTRAINT fk_order_items_order
        FOREIGN KEY (order_id) REFERENCES orders (id),
    CONSTRAINT fk_order_items_product
        FOREIGN KEY (product_id) REFERENCES products (id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS courier_shifts (
    id INT NOT NULL AUTO_INCREMENT,
    courier_id INT NOT NULL,
    started_at DATETIME NOT NULL,
    ended_at DATETIME NULL,
    PRIMARY KEY (id),
    KEY ix_courier_shifts_courier_id (courier_id),
    CONSTRAINT fk_courier_shifts_courier
        FOREIGN KEY (courier_id) REFERENCES users (id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS courier_locations (
    courier_id INT NOT NULL,
    latitude DOUBLE NOT NULL,
    longitude DOUBLE NOT NULL,
    updated_at DATETIME NOT NULL,
    PRIMARY KEY (courier_id),
    CONSTRAINT fk_courier_locations_courier
        FOREIGN KEY (courier_id) REFERENCES users (id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS notifications (
    id INT NOT NULL AUTO_INCREMENT,
    user_id INT NOT NULL,
    order_id INT NULL,
    message VARCHAR(255) NOT NULL,
    is_read BOOLEAN NOT NULL DEFAULT FALSE,
    created_at DATETIME NOT NULL,
    PRIMARY KEY (id),
    KEY ix_notifications_user_id (user_id),
    CONSTRAINT fk_notifications_user
        FOREIGN KEY (user_id) REFERENCES users (id),
    CONSTRAINT fk_notifications_order
        FOREIGN KEY (order_id) REFERENCES orders (id)
) ENGINE=InnoDB;
