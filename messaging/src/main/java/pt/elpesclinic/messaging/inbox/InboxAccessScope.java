package pt.elpesclinic.messaging.inbox;

import java.util.Objects;

public record InboxAccessScope(String clinicId, String staffId) {
    public InboxAccessScope {
        clinicId = required(clinicId, "clinicId");
        staffId = required(staffId, "staffId");
    }

    private static String required(String value, String field) {
        var checked = Objects.requireNonNull(value, field + " must not be null");
        if (checked.isBlank() || checked.indexOf('\u0000') >= 0) {
            throw new IllegalArgumentException(field + " must not be blank or contain NUL");
        }
        return checked;
    }
}
