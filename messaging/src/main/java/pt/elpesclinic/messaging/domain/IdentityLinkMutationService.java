package pt.elpesclinic.messaging.domain;

import java.time.Instant;
import java.util.Objects;
import java.util.Optional;
import java.util.function.Function;
import java.util.function.Predicate;

public final class IdentityLinkMutationService {
    private final IdentityLinkAuthorizer authorizer;
    private final Function<String, Optional<ChannelIdentity>> identityResolver;
    private final Predicate<String> contactExists;

    public IdentityLinkMutationService(
            IdentityLinkAuthorizer authorizer,
            Function<String, Optional<ChannelIdentity>> identityResolver,
            Predicate<String> contactExists) {
        this.authorizer = Objects.requireNonNull(authorizer, "authorizer must not be null");
        this.identityResolver =
                Objects.requireNonNull(identityResolver, "identityResolver must not be null");
        this.contactExists = Objects.requireNonNull(contactExists, "contactExists must not be null");
    }

    public LinkMutationResult mutate(
            String sessionId,
            IdentityLinkMutation mutation,
            Instant now) {
        var authorization = Objects.requireNonNull(
                authorizer.authorize(sessionId), "authorizer result must not be null");
        if (!authorization.isAuthorized()) {
            return LinkMutationResult.accessDenied();
        }

        var command = Objects.requireNonNull(mutation, "mutation must not be null");
        var occurredAt = DomainValidation.instant(now, "now");
        var prior = Objects.requireNonNull(
                        identityResolver.apply(command.identityId()),
                        "identityResolver result must not be null")
                .orElseThrow(() -> new IllegalArgumentException("Channel identity not found"));
        if (!prior.id().equals(command.identityId())) {
            throw new IllegalStateException("Identity resolver returned a different identity");
        }

        ChannelIdentity updated;
        if (command.operation() == IdentityLinkMutation.Operation.LINK) {
            if (!contactExists.test(command.contactId())) {
                throw new IllegalArgumentException("Contact not found");
            }
            updated = IdentityLinker.link(
                    prior, command.contactId(), command.expectedVersion(), occurredAt);
        } else {
            updated = IdentityLinker.unlink(prior, command.expectedVersion(), occurredAt);
        }

        var audit = IdentityLinkAuditRecord.between(
                authorization.actorId(), prior, updated, occurredAt);
        return LinkMutationResult.accepted(updated, audit);
    }
}
