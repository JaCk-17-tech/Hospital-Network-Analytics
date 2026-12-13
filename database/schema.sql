-- Normalized MySQL schema for Hospital Network Analytics
-- Preserves existing `cities` table and adds normalized hospital, specialty & facility tables.

CREATE TABLE IF NOT EXISTS cities (
    city_id INT NOT NULL AUTO_INCREMENT,
    city_name VARCHAR(100) NOT NULL,
    state VARCHAR(100) NOT NULL,
    PRIMARY KEY (city_id),
    UNIQUE KEY uq_city_state (city_name, state)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS hospitals (
    hospital_id INT NOT NULL AUTO_INCREMENT,
    hospital_name VARCHAR(255) NOT NULL,
    city_id INT NOT NULL,
    hospital_type ENUM('Government', 'Private') NOT NULL DEFAULT 'Private',
    address TEXT NULL,
    contact_number VARCHAR(100) NULL,
    email VARCHAR(150) NULL,
    website VARCHAR(255) NULL,
    latitude DECIMAL(10, 7) NULL,
    longitude DECIMAL(10, 7) NULL,
    rating DECIMAL(3, 2) NULL,
    review_count INT NULL,
    emergency_available TINYINT(1) NULL,
    icu_available TINYINT(1) NULL,
    pharmacy_available TINYINT(1) NULL,
    lab_available TINYINT(1) NULL,
    doctors_info TEXT NULL,
    source_url VARCHAR(500) NULL,
    scraped_at DATETIME NULL,
    PRIMARY KEY (hospital_id),
    UNIQUE KEY uq_hospital_city (hospital_name, city_id),
    INDEX idx_hospitals_city (city_id),
    INDEX idx_hospitals_type (hospital_type),
    INDEX idx_hospitals_coords (latitude, longitude),
    CONSTRAINT fk_hospitals_city FOREIGN KEY (city_id) REFERENCES cities(city_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS specialties (
    specialty_id INT NOT NULL AUTO_INCREMENT,
    specialty_name VARCHAR(120) NOT NULL,
    PRIMARY KEY (specialty_id),
    UNIQUE KEY uq_specialty_name (specialty_name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS hospital_specialties (
    hospital_id INT NOT NULL,
    specialty_id INT NOT NULL,
    PRIMARY KEY (hospital_id, specialty_id),
    CONSTRAINT fk_hs_hospital FOREIGN KEY (hospital_id) REFERENCES hospitals(hospital_id) ON DELETE CASCADE,
    CONSTRAINT fk_hs_specialty FOREIGN KEY (specialty_id) REFERENCES specialties(specialty_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS facilities (
    facility_id INT NOT NULL AUTO_INCREMENT,
    facility_name VARCHAR(120) NOT NULL,
    PRIMARY KEY (facility_id),
    UNIQUE KEY uq_facility_name (facility_name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS hospital_facilities (
    hospital_id INT NOT NULL,
    facility_id INT NOT NULL,
    PRIMARY KEY (hospital_id, facility_id),
    CONSTRAINT fk_hf_hospital FOREIGN KEY (hospital_id) REFERENCES hospitals(hospital_id) ON DELETE CASCADE,
    CONSTRAINT fk_hf_facility FOREIGN KEY (facility_id) REFERENCES facilities(facility_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
