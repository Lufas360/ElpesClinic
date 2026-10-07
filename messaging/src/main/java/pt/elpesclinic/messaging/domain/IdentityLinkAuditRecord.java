package pt.elpesclinic.messaging.domain;

import java.time.Instant;
import java.util.Objects;

public record IdentityLinkAuditRecord(
        String actorId,
        String identityId,
        AssociationState priorState,
        AssociationState newState,
        Instant occurredAt) {

    public IdentityLinkAuditRecord {
        actorId = DomainValidation.required(actorId, "actorId");
        identityId = DomainValidation.required(identityId, "identityId");
        priorState = Objects.requireNonNull(priorState, "priorState must not be null");
        newState = Objects.requireNonNull(newState, "newState must not be null");
        occurredAt = DomainValidation.instant(occurredAt, "occurredAt");
    }

    static IdentityLinkAuditRecord between(
            String actorId, ChannelIdentity prior, ChannelIdentity updated, Instant occurredAt) {
        return new IdentityLinkAuditRecord(
                actorId,
                prior.id(),
                AssociationState.from(prior),
                AssociationState.from(updated),
                occurredAt);
    }

    public record AssociationState(LinkState linkState, String contactId) {
        public AssociationState {
            linkState = Objects.requireNonNull(linkState, "linkState must not be null");
            if (linkState == LinkState.LINKED) {
                contactId = DomainValidation.required(contactId, "contactId");
            } else if (contactId != null) {
                throw new IllegalArgumentException(
                        "Only a linked association state may reference a contact");
            }
        }

        static AssociationState from(ChannelIdentity identity) {
            return new AssociationState(identity.linkState(), identity.contactId());
        }
    }
}
