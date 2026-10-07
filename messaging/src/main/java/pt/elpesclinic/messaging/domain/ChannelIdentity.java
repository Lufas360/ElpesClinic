package pt.elpesclinic.messaging.domain;

import java.time.Instant;
import java.util.Objects;

public record ChannelIdentity(
        String id,
        String provider,
        String channel,
        String connectionId,
        String externalParticipantId,
        String providerDisplayName,
        String normalizedAddress,
        String contactId,
        LinkState linkState,
        Instant createdAt,
        Instant updatedAt) {

    public ChannelIdentity {
        id = DomainValidation.required(id, "id");
        provider = DomainValidation.required(provider, "provider");
        channel = DomainValidation.required(channel, "channel");
        connectionId = DomainValidation.required(connectionId, "connectionId");
        externalParticipantId =
                DomainValidation.required(externalParticipantId, "externalParticipantId");
        providerDisplayName =
                DomainValidation.optional(providerDisplayName, "providerDisplayName");
        normalizedAddress = DomainValidation.optional(normalizedAddress, "normalizedAddress");
        linkState = Objects.requireNonNull(linkState, "linkState must not be null");
        createdAt = DomainValidation.instant(createdAt, "createdAt");
        updatedAt = DomainValidation.instant(updatedAt, "updatedAt");

        if (linkState == LinkState.LINKED) {
            contactId = DomainValidation.required(contactId, "contactId");
        } else if (contactId != null) {
            throw new IllegalArgumentException("Only a linked identity may reference a contact");
        }
    }

    public static ChannelIdentity unlinked(
            String id,
            String provider,
            String channel,
            String connectionId,
            String externalParticipantId,
            String providerDisplayName,
            String normalizedAddress,
            Instant now) {
        return new ChannelIdentity(
                id,
                provider,
                channel,
                connectionId,
                externalParticipantId,
                providerDisplayName,
                normalizedAddress,
                null,
                LinkState.UNLINKED,
                now,
                now);
    }

    public NamespaceKey namespaceKey() {
        return new NamespaceKey(provider, channel, connectionId, externalParticipantId);
    }

    public record NamespaceKey(
            String provider, String channel, String connectionId, String externalParticipantId) {

        public NamespaceKey {
            provider = DomainValidation.required(provider, "provider");
            channel = DomainValidation.required(channel, "channel");
            connectionId = DomainValidation.required(connectionId, "connectionId");
            externalParticipantId =
                    DomainValidation.required(externalParticipantId, "externalParticipantId");
        }
    }
}
