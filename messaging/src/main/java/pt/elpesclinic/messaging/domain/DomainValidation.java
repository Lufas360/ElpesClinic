package pt.elpesclinic.messaging.domain;

import java.time.Instant;
import java.util.Objects;

final class DomainValidation {
    private DomainValidation() {}

    static String required(String value, String field) {
        if (value == null || value.isBlank()) {
            throw new IllegalArgumentException(field + " must be a non-empty string");
        }
        return value;
    }

    static String optional(String value, String field) {
        return value == null ? null : required(value, field);
    }

    static Instant instant(Instant value, String field) {
        return Objects.requireNonNull(value, field + " must not be null");
    }
}
