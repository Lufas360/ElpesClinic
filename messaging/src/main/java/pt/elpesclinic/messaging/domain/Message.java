package pt.elpesclinic.messaging.domain;

import java.time.Instant;
import java.util.Objects;

public record Message(
        String id,
        String conversationId,
        ProviderNamespace namespace,
        ProviderReference providerEventReference,
        ProviderReference providerMessageReference,
        ProviderReference participantReference,
        Direction direction,
        Type type,
        String content,
        Status status,
        Instant providerOccurredAt,
        Instant serverReceivedAt) {

    public Message {
        id = DomainValidation.required(id, "id");
        conversationId = DomainValidation.required(conversationId, "conversationId");
        namespace = Objects.requireNonNull(namespace, "namespace must not be null");
        providerEventReference = optionalReference(
                providerEventReference, ProviderReference.Kind.EVENT, "providerEventReference");
        providerMessageReference = optionalReference(
                providerMessageReference, ProviderReference.Kind.MESSAGE, "providerMessageReference");
        participantReference = requiredReference(
                participantReference, ProviderReference.Kind.PARTICIPANT, "participantReference");
        direction = Objects.requireNonNull(direction, "direction must not be null");
        type = Objects.requireNonNull(type, "type must not be null");
        content = DomainValidation.required(content, "content");
        status = Objects.requireNonNull(status, "status must not be null");
        serverReceivedAt = DomainValidation.instant(serverReceivedAt, "serverReceivedAt");

        if ((providerEventReference != null
                        && !namespace.equals(providerEventReference.namespace()))
                || (providerMessageReference != null
                        && !namespace.equals(providerMessageReference.namespace()))
                || !namespace.equals(participantReference.namespace())) {
            throw new IllegalArgumentException("Message references must share its namespace");
        }

        if (direction == Direction.INBOUND) {
            Objects.requireNonNull(
                    providerEventReference, "Inbound providerEventReference must not be null");
            Objects.requireNonNull(
                    providerMessageReference, "Inbound providerMessageReference must not be null");
            providerOccurredAt =
                    DomainValidation.instant(providerOccurredAt, "inbound providerOccurredAt");
            if (status != Status.RECEIVED) {
                throw new IllegalArgumentException("An inbound message must start as received");
            }
        } else if (status == Status.RECEIVED) {
            throw new IllegalArgumentException("An outbound message cannot be received");
        }
    }

    public enum Direction {
        INBOUND,
        OUTBOUND
    }

    public enum Type {
        TEXT,
        UNSUPPORTED
    }

    public enum Status {
        RECEIVED,
        PENDING,
        ACCEPTED,
        SENT,
        DELIVERED,
        READ,
        FAILED,
        UNKNOWN
    }

    private static ProviderReference requiredReference(
            ProviderReference reference, ProviderReference.Kind kind, String field) {
        return Objects.requireNonNull(optionalReference(reference, kind, field), field + " must not be null");
    }

    private static ProviderReference optionalReference(
            ProviderReference reference, ProviderReference.Kind kind, String field) {
        if (reference != null && reference.kind() != kind) {
            throw new IllegalArgumentException(field + " has the wrong reference kind");
        }
        return reference;
    }
}
