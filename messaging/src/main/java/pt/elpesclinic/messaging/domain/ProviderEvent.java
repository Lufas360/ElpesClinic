package pt.elpesclinic.messaging.domain;

import java.time.Instant;
import java.util.Objects;

public record ProviderEvent(
        ProviderReference eventReference,
        ProviderReference messageReference,
        ProviderReference participantReference,
        String content,
        Instant providerOccurredAt,
        Instant serverReceivedAt) {

    public ProviderEvent {
        eventReference = requireKind(eventReference, ProviderReference.Kind.EVENT, "eventReference");
        messageReference =
                requireKind(messageReference, ProviderReference.Kind.MESSAGE, "messageReference");
        participantReference = requireKind(
                participantReference, ProviderReference.Kind.PARTICIPANT, "participantReference");
        content = DomainValidation.required(content, "content");
        providerOccurredAt = DomainValidation.instant(providerOccurredAt, "providerOccurredAt");
        serverReceivedAt = DomainValidation.instant(serverReceivedAt, "serverReceivedAt");

        var namespace = eventReference.namespace();
        if (!namespace.equals(messageReference.namespace())
                || !namespace.equals(participantReference.namespace())) {
            throw new IllegalArgumentException("Provider event references must share one namespace");
        }
    }

    public static ProviderEvent inboundText(
            ProviderReference eventReference,
            ProviderReference messageReference,
            ProviderReference participantReference,
            String content,
            Instant providerOccurredAt,
            Instant serverReceivedAt) {
        return new ProviderEvent(
                eventReference,
                messageReference,
                participantReference,
                content,
                providerOccurredAt,
                serverReceivedAt);
    }

    public ProviderNamespace namespace() {
        return eventReference.namespace();
    }

    private static ProviderReference requireKind(
            ProviderReference reference, ProviderReference.Kind kind, String field) {
        var required = Objects.requireNonNull(reference, field + " must not be null");
        if (required.kind() != kind) {
            throw new IllegalArgumentException(field + " has the wrong reference kind");
        }
        return required;
    }
}
