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
        Instant updatedAt,
        long version) {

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
        if (version < 0) {
            throw new IllegalArgumentException("version must not be negative");
        }

        if (linkState == LinkState.LINKED) {
            contactId = DomainValidation.required(contactId, "contactId");
        } else if (contactId != null) {
            throw new IllegalArgumentException("Only a linked identity may reference a contact");
        }
    }

    public ChannelIdentity(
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
        this(
                id,
                provider,
                channel,
                connectionId,
                externalParticipantId,
                providerDisplayName,
                normalizedAddress,
                contactId,
                linkState,
                createdAt,
                updatedAt,
                0);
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
                now,
                0);
    }

    public NamespaceKey namespaceKey() {
        return new NamespaceKey(provider, channel, connectionId, externalParticipantId);
    }

    ChannelIdentity transition(String nextContactId, LinkState nextState, Instant now) {
        var transitionTime = DomainValidation.instant(now, "now");
        if (transitionTime.isBefore(updatedAt)) {
            throw new IllegalArgumentException("now must not be before updatedAt");
        }

        return new ChannelIdentity(
                id,
                provider,
                channel,
                connectionId,
                externalParticipantId,
                providerDisplayName,
                normalizedAddress,
                nextContactId,
                nextState,
                createdAt,
                transitionTime,
                version + 1);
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
