-- QueueCast - MySQL 8.0 schema (optional; the app uses SQLite by default)
-- Run in MySQL Workbench or:  mysql -u root -p < database/schema.sql

CREATE DATABASE IF NOT EXISTS queuecast CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE queuecast;

CREATE TABLE IF NOT EXISTS Users (
  user_id       INT AUTO_INCREMENT PRIMARY KEY,
  name          VARCHAR(100) NOT NULL,
  email         VARCHAR(255) NOT NULL UNIQUE,
  password_hash VARCHAR(255) NOT NULL,
  created_at    DATETIME NOT NULL
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS Locations (
  location_id   INT AUTO_INCREMENT PRIMARY KEY,
  location_name VARCHAR(200) NOT NULL,
  category      VARCHAR(50)  NOT NULL,
  address       VARCHAR(255) NOT NULL,
  default_rate  DOUBLE NOT NULL DEFAULT 0.4,   -- typical people served per minute
  INDEX idx_category (category)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS Queue_Checkins (
  checkin_id   INT AUTO_INCREMENT PRIMARY KEY,
  location_id  INT NOT NULL,
  user_id      INT NULL,
  people_ahead INT NOT NULL,
  wait_so_far  INT NOT NULL,
  created_at   DATETIME NOT NULL,              -- written by the server, not the client
  FOREIGN KEY (location_id) REFERENCES Locations(location_id),
  FOREIGN KEY (user_id)     REFERENCES Users(user_id),
  INDEX idx_checkin_loc_time (location_id, created_at)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS Reports (
  report_id   INT AUTO_INCREMENT PRIMARY KEY,
  location_id INT NOT NULL,
  user_id     INT NULL,
  report_type ENUM('confirm','dispute') NOT NULL,
  created_at  DATETIME NOT NULL,
  FOREIGN KEY (location_id) REFERENCES Locations(location_id),
  FOREIGN KEY (user_id)     REFERENCES Users(user_id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS Historical_Data (
  location_id  INT NOT NULL,
  day_of_week  TINYINT NOT NULL,               -- 0 = Monday ... 6 = Sunday
  time_slot    VARCHAR(20) NOT NULL,           -- Morning / Afternoon / Evening
  average_wait DOUBLE NOT NULL,
  sample_count INT NOT NULL,
  PRIMARY KEY (location_id, day_of_week, time_slot),
  FOREIGN KEY (location_id) REFERENCES Locations(location_id)
) ENGINE=InnoDB;
