package pt.elpesclinic.messaging.domain;

import java.util.Objects;

public record LinkMutationResult(
        Status status, ChannelIdentity identity, IdentityLinkAuditRecord auditRecord) {

    public LinkMutationResult {
        status = Objects.requireNonNull(status, "status must not be null");
        if (status == Status.ACCESS_DENIED) {
            if (identity != null || auditRecord != null) {
                throw new IllegalArgumentException(
                        "An access-denied result must not reveal identity or audit data");
            }
        } else {
            identity = Objects.requireNonNull(identity, "identity must not be null");
            auditRecord = Objects.requireNonNull(auditRecord, "auditRecord must not be null");
        }
    }

    public static LinkMutationResult accessDenied() {
        return new LinkMutationResult(Status.ACCESS_DENIED, null, null);
    }

    static LinkMutationResult accepted(
            ChannelIdentity identity, IdentityLinkAuditRecord auditRecord) {
        return new LinkMutationResult(Status.ACCEPTED, identity, auditRecord);
    }

    public enum Status {
        ACCEPTED,
        ACCESS_DENIED
    }
}
