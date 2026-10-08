package pt.elpesclinic.messaging.inbox;

import java.util.Objects;

public record ContactSummary(String id, String displayName) {
    public ContactSummary {
        id = required(id, "id");
        displayName = required(displayName, "displayName");
    }

    private static String required(String value, String field) {
        var checked = Objects.requireNonNull(value, field + " must not be null");
        if (checked.isBlank() || checked.indexOf('\u0000') >= 0) {
            throw new IllegalArgumentException(field + " must not be blank or contain NUL");
        }
        return checked;
    }
}
