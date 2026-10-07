package pt.elpesclinic.messaging.domain;

import java.util.Objects;

public record IdentityLinkMutation(
        Operation operation, String identityId, String contactId, long expectedVersion) {

    public IdentityLinkMutation {
        operation = Objects.requireNonNull(operation, "operation must not be null");
        identityId = DomainValidation.required(identityId, "identityId");
        if (expectedVersion < 0) {
            throw new IllegalArgumentException("expectedVersion must not be negative");
        }

        if (operation == Operation.LINK) {
            contactId = DomainValidation.required(contactId, "contactId");
        } else if (contactId != null) {
            throw new IllegalArgumentException("An unlink mutation must not name a contact");
        }
    }

    public static IdentityLinkMutation link(
            String identityId, String contactId, long expectedVersion) {
        return new IdentityLinkMutation(Operation.LINK, identityId, contactId, expectedVersion);
    }

    public static IdentityLinkMutation unlink(String identityId, long expectedVersion) {
        return new IdentityLinkMutation(Operation.UNLINK, identityId, null, expectedVersion);
    }

    public enum Operation {
        LINK,
        UNLINK
    }
}
