package pt.elpesclinic.messaging.domain;

import java.time.Instant;
import java.util.List;
import java.util.Objects;

public final class IdentityLinker {
    private IdentityLinker() {}

    public static ChannelIdentity reviewCandidates(
            ChannelIdentity identity,
            List<String> candidateContactIds,
            long expectedVersion,
            Instant now) {
        requireCurrent(identity, expectedVersion);
        Objects.requireNonNull(candidateContactIds, "candidateContactIds must not be null")
                .forEach(candidate -> DomainValidation.required(candidate, "candidateContactId"));

        if (identity.linkState() == LinkState.LINKED || candidateContactIds.isEmpty()) {
            return identity;
        }
        if (identity.linkState() == LinkState.NEEDS_REVIEW) {
            return identity;
        }
        return identity.transition(null, LinkState.NEEDS_REVIEW, now);
    }

    public static ChannelIdentity link(
            ChannelIdentity identity,
            String contactId,
            long expectedVersion,
            Instant now) {
        requireCurrent(identity, expectedVersion);
        var targetContactId = DomainValidation.required(contactId, "contactId");

        if (identity.linkState() == LinkState.LINKED
                && identity.contactId().equals(targetContactId)) {
            return identity;
        }
        return identity.transition(targetContactId, LinkState.LINKED, now);
    }

    public static ChannelIdentity unlink(
            ChannelIdentity identity, long expectedVersion, Instant now) {
        requireCurrent(identity, expectedVersion);
        if (identity.linkState() == LinkState.UNLINKED) {
            return identity;
        }
        return identity.transition(null, LinkState.UNLINKED, now);
    }

    private static void requireCurrent(ChannelIdentity identity, long expectedVersion) {
        Objects.requireNonNull(identity, "identity must not be null");
        if (identity.version() != expectedVersion) {
            throw new IdentityVersionConflictException(expectedVersion, identity.version());
        }
    }
}
