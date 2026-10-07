package pt.elpesclinic.messaging.domain;

import java.time.Instant;

public record Contact(
        String id,
        String displayName,
        String source,
        Instant createdAt,
        Instant updatedAt) {

    public Contact {
        id = DomainValidation.required(id, "id");
        displayName = DomainValidation.required(displayName, "displayName");
        source = DomainValidation.required(source, "source");
        createdAt = DomainValidation.instant(createdAt, "createdAt");
        updatedAt = DomainValidation.instant(updatedAt, "updatedAt");
    }
}
