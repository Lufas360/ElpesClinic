package pt.elpesclinic.messaging.mock;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.time.Clock;
import java.time.Instant;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.HexFormat;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.Optional;
import pt.elpesclinic.messaging.domain.Message;
import pt.elpesclinic.messaging.domain.MessagingChannel;
import pt.elpesclinic.messaging.domain.ProviderEvent;
import pt.elpesclinic.messaging.domain.ProviderNamespace;
import pt.elpesclinic.messaging.domain.ProviderReference;
import pt.elpesclinic.messaging.domain.SendOutcome;
import pt.elpesclinic.messaging.domain.SendTextCommand;
import pt.elpesclinic.messaging.port.MessagingProvider;

public final class MockMessagingProvider implements MessagingProvider {
    private static final String UNSUPPORTED_PLACEHOLDER = "Conteúdo não suportado.";

    private final ProviderNamespace namespace;
    private final Clock clock;
    private final ArrayDeque<SendOutcome> queuedOutcomes = new ArrayDeque<>();
    private final List<Message> messages = new ArrayList<>();
    private final List<SendOutcome> sendResults = new ArrayList<>();
    private final Map<String, SendRecord> sendsByIdempotencyKey = new LinkedHashMap<>();
    private final Map<String, String> messageIdByProviderMessageId = new LinkedHashMap<>();
    private final Map<String, String> messageIdByEventId = new LinkedHashMap<>();
    private final Map<String, Instant> latestStatusAt = new LinkedHashMap<>();
    private int providerSendAttempts;

    public MockMessagingProvider(ProviderNamespace namespace, Clock clock) {
        this.namespace = Objects.requireNonNull(namespace, "namespace must not be null");
        this.clock = Objects.requireNonNull(clock, "clock must not be null");
    }

    @Override
    public String provider() {
        return namespace.provider();
    }

    @Override
    public MessagingChannel channel() {
        return namespace.channel();
    }

    public ProviderNamespace namespace() {
        return namespace;
    }

    public synchronized void enqueueSendOutcome(SendOutcome outcome) {
        queuedOutcomes.addLast(Objects.requireNonNull(outcome, "outcome must not be null"));
    }

    @Override
    public synchronized SendOutcome sendText(SendTextCommand command) {
        var checked = Objects.requireNonNull(command, "command must not be null");
        if (!namespace.connectionId().equals(checked.connectionId())) {
            throw new IllegalArgumentException("Command connection does not match mock namespace");
        }

        var existing = sendsByIdempotencyKey.get(checked.idempotencyKey());
        if (existing != null) {
            if (existing.command().equals(checked)) {
                return existing.outcome();
            }
            return SendOutcome.rejected("IDEMPOTENCY_CONFLICT");
        }

        providerSendAttempts++;
        var outcome = queuedOutcomes.isEmpty()
                ? SendOutcome.unknown("MOCK_PROVIDER_NO_OUTCOME")
                : queuedOutcomes.removeFirst();
        var message = outboundMessage(checked, outcome);
        messages.add(message);
        sendResults.add(outcome);
        sendsByIdempotencyKey.put(
                checked.idempotencyKey(), new SendRecord(checked, outcome, message.id()));
        if (message.providerMessageReference() != null) {
            messageIdByProviderMessageId.put(
                    message.providerMessageReference().externalId(), message.id());
        }
        return outcome;
    }

    public synchronized Message receive(MockInboundEvent event) {
        var checked = Objects.requireNonNull(event, "event must not be null");
        var existingProviderMessageId = messageIdByProviderMessageId.get(checked.providerMessageId());
        if (checked.selfEcho() && existingProviderMessageId != null) {
            return messageById(existingProviderMessageId);
        }
        var existingEventId = messageIdByEventId.get(checked.eventId());
        if (existingEventId != null) {
            return messageById(existingEventId);
        }
        if (existingProviderMessageId != null) {
            return messageById(existingProviderMessageId);
        }

        var safeContent = checked.contentType() == MockInboundEvent.ContentType.TEXT
                ? checked.content()
                : UNSUPPORTED_PLACEHOLDER;
        var eventReference = ProviderReference.event(namespace, checked.eventId());
        var messageReference =
                ProviderReference.message(namespace, checked.providerMessageId());
        var participantReference =
                ProviderReference.participant(namespace, checked.participantId());
        var providerEvent = new ProviderEvent(
                eventReference,
                messageReference,
                participantReference,
                safeContent,
                checked.providerOccurredAt(),
                clock.instant());
        var message = new Message(
                stableId("message", checked.eventId()),
                checked.conversationId(),
                namespace,
                providerEvent.eventReference(),
                providerEvent.messageReference(),
                providerEvent.participantReference(),
                Message.Direction.INBOUND,
                checked.contentType() == MockInboundEvent.ContentType.TEXT
                        ? Message.Type.TEXT
                        : Message.Type.UNSUPPORTED,
                safeContent,
                Message.Status.RECEIVED,
                checked.providerOccurredAt(),
                providerEvent.serverReceivedAt());
        messages.add(message);
        messageIdByEventId.put(checked.eventId(), message.id());
        messageIdByProviderMessageId.put(checked.providerMessageId(), message.id());
        return message;
    }

    public synchronized boolean applyStatusEvent(
            String providerMessageId, Message.Status status, Instant providerOccurredAt) {
        var checkedProviderMessageId = required(providerMessageId, "providerMessageId");
        var checkedStatus = Objects.requireNonNull(status, "status must not be null");
        var checkedOccurredAt = Objects.requireNonNull(
                providerOccurredAt, "providerOccurredAt must not be null");
        var messageId = messageIdByProviderMessageId.get(checkedProviderMessageId);
        if (messageId == null) {
            return false;
        }
        var index = messageIndex(messageId);
        var current = messages.get(index);
        if (current.direction() != Message.Direction.OUTBOUND
                || !mayAdvance(current.status(), checkedStatus)) {
            return false;
        }
        var latest = latestStatusAt.get(checkedProviderMessageId);
        if (latest != null && checkedOccurredAt.isBefore(latest)) {
            return false;
        }

        messages.set(index, withStatus(current, checkedStatus));
        latestStatusAt.put(checkedProviderMessageId, checkedOccurredAt);
        return true;
    }

    public synchronized Optional<Message> findByProviderMessageId(String providerMessageId) {
        var messageId = messageIdByProviderMessageId.get(required(
                providerMessageId, "providerMessageId"));
        return messageId == null ? Optional.empty() : Optional.of(messageById(messageId));
    }

    public synchronized List<Message> messages() {
        return List.copyOf(messages);
    }

    public synchronized List<SendOutcome> sendResults() {
        return List.copyOf(sendResults);
    }

    public synchronized int providerSendAttempts() {
        return providerSendAttempts;
    }

    private Message outboundMessage(SendTextCommand command, SendOutcome outcome) {
        var messageId = stableId("outbound", command.idempotencyKey());
        var providerReference = outcome.providerMessageId() == null
                ? null
                : ProviderReference.message(namespace, outcome.providerMessageId());
        return new Message(
                messageId,
                command.conversationId(),
                namespace,
                null,
                providerReference,
                ProviderReference.participant(namespace, command.participantId()),
                Message.Direction.OUTBOUND,
                Message.Type.TEXT,
                command.text(),
                outcome.messageStatus(),
                null,
                clock.instant());
    }

    private Message messageById(String messageId) {
        return messages.stream()
                .filter(message -> message.id().equals(messageId))
                .findFirst()
                .orElseThrow(() -> new IllegalStateException("Mock message index is inconsistent"));
    }

    private int messageIndex(String messageId) {
        for (int index = 0; index < messages.size(); index++) {
            if (messages.get(index).id().equals(messageId)) {
                return index;
            }
        }
        throw new IllegalStateException("Mock message index is inconsistent");
    }

    private static Message withStatus(Message message, Message.Status status) {
        return new Message(
                message.id(),
                message.conversationId(),
                message.namespace(),
                message.providerEventReference(),
                message.providerMessageReference(),
                message.participantReference(),
                message.direction(),
                message.type(),
                message.content(),
                status,
                message.providerOccurredAt(),
                message.serverReceivedAt());
    }

    private static boolean mayAdvance(Message.Status current, Message.Status next) {
        if (current == next) {
            return false;
        }
        if (current == Message.Status.FAILED || current == Message.Status.READ) {
            return false;
        }
        if (next == Message.Status.FAILED) {
            return current == Message.Status.PENDING
                    || current == Message.Status.ACCEPTED
                    || current == Message.Status.SENT
                    || current == Message.Status.UNKNOWN;
        }
        return deliveryRank(next) > deliveryRank(current);
    }

    private static int deliveryRank(Message.Status status) {
        return switch (status) {
            case PENDING -> 0;
            case ACCEPTED -> 1;
            case SENT -> 2;
            case DELIVERED -> 3;
            case READ -> 4;
            case RECEIVED, FAILED, UNKNOWN -> -1;
        };
    }

    private String stableId(String prefix, String value) {
        try {
            var digest = MessageDigest.getInstance("SHA-256");
            digest.update(namespace.provider().getBytes(StandardCharsets.UTF_8));
            digest.update((byte) 0);
            digest.update(namespace.channel().name().getBytes(StandardCharsets.UTF_8));
            digest.update((byte) 0);
            digest.update(namespace.connectionId().getBytes(StandardCharsets.UTF_8));
            digest.update((byte) 0);
            digest.update(value.getBytes(StandardCharsets.UTF_8));
            return prefix + "-" + HexFormat.of().formatHex(digest.digest());
        } catch (NoSuchAlgorithmException error) {
            throw new IllegalStateException("SHA-256 is unavailable", error);
        }
    }

    private static String required(String value, String field) {
        var checked = Objects.requireNonNull(value, field + " must not be null");
        if (checked.isBlank() || checked.indexOf('\u0000') >= 0) {
            throw new IllegalArgumentException(field + " must not be blank or contain NUL");
        }
        return checked;
    }

    private record SendRecord(SendTextCommand command, SendOutcome outcome, String messageId) {}
}
