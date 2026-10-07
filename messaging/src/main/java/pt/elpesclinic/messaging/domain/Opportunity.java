package pt.elpesclinic.messaging.domain;

import java.time.Instant;

public record Opportunity(
        String id,
        String contactId,
        String interest,
        String source,
        Instant createdAt,
        Instant updatedAt) {

    public Opportunity {
        id = DomainValidation.required(id, "id");
        contactId = DomainValidation.required(contactId, "contactId");
        interest = DomainValidation.required(interest, "interest");
        source = DomainValidation.required(source, "source");
        createdAt = DomainValidation.instant(createdAt, "createdAt");
        updatedAt = DomainValidation.instant(updatedAt, "updatedAt");
    }
}
