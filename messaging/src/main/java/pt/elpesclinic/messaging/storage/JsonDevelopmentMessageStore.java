package pt.elpesclinic.messaging.storage;

import com.fasterxml.jackson.core.StreamReadFeature;
import com.fasterxml.jackson.databind.DeserializationFeature;
import com.fasterxml.jackson.databind.SerializationFeature;
import com.fasterxml.jackson.databind.json.JsonMapper;
import com.fasterxml.jackson.datatype.jsr310.JavaTimeModule;
import java.io.IOException;
import java.nio.channels.FileChannel;
import java.nio.file.AtomicMoveNotSupportedException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.nio.file.StandardOpenOption;
import java.time.Instant;
import java.util.HashSet;
import java.util.List;
import java.util.Objects;
import java.util.Optional;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.ConcurrentMap;
import pt.elpesclinic.messaging.domain.Message;
import pt.elpesclinic.messaging.domain.ProviderEvent;
import pt.elpesclinic.messaging.domain.ProviderReference;
import pt.elpesclinic.messaging.port.MessageStore;

public final class JsonDevelopmentMessageStore implements MessageStore, AutoCloseable {
    private static final int DOCUMENT_VERSION = 1;
    private static final ConcurrentMap<Path, Object> PATH_LOCKS = new ConcurrentHashMap<>();
    private static final JsonMapper JSON = JsonMapper.builder()
            .addModule(new JavaTimeModule())
            .enable(StreamReadFeature.STRICT_DUPLICATE_DETECTION)
            .enable(DeserializationFeature.FAIL_ON_TRAILING_TOKENS)
            .enable(DeserializationFeature.FAIL_ON_NULL_FOR_PRIMITIVES)
            .disable(SerializationFeature.WRITE_DATES_AS_TIMESTAMPS)
            .build();

    private final Path storePath;
    private final Object pathLock;
    private StoreDocument document;

    private JsonDevelopmentMessageStore(
            Path storePath, Object pathLock, StoreDocument document) {
        this.storePath = storePath;
        this.pathLock = pathLock;
        this.document = document;
    }

    public static JsonDevelopmentMessageStore open(Path configuredPath, Environment environment) {
        var checkedEnvironment =
                Objects.requireNonNull(environment, "environment must not be null");
        if (checkedEnvironment == Environment.PRODUCTION) {
            throw new IllegalStateException(
                    "Development JSON message store is unavailable in production");
        }

        var fixedPath = Objects.requireNonNull(configuredPath, "configuredPath must not be null")
                .toAbsolutePath()
                .normalize();
        if (fixedPath.getFileName() == null) {
            throw new IllegalArgumentException("configuredPath must name a store file");
        }

        var pathLock = PATH_LOCKS.computeIfAbsent(fixedPath, ignored -> new Object());
        synchronized (pathLock) {
            try {
                if (Files.exists(fixedPath)) {
                    return new JsonDevelopmentMessageStore(
                            fixedPath, pathLock, readDocument(fixedPath));
                }
                var empty = StoreDocument.empty();
                writeDocument(fixedPath, empty);
                return new JsonDevelopmentMessageStore(fixedPath, pathLock, empty);
            } catch (InvalidStoreDocument error) {
                throw new IllegalStateException("Invalid development message store");
            } catch (IOException error) {
                throw new IllegalStateException("Could not open development message store", error);
            }
        }
    }

    @Override
    public Optional<Message> findMessage(String messageId) {
        Objects.requireNonNull(messageId, "messageId must not be null");
        synchronized (pathLock) {
            refresh();
            return document.messages().stream()
                    .filter(message -> message.id().equals(messageId))
                    .findFirst();
        }
    }

    @Override
    public Optional<Message> findByProviderReference(
            ProviderReference providerMessageReference) {
        Objects.requireNonNull(
                providerMessageReference, "providerMessageReference must not be null");
        if (providerMessageReference.kind() != ProviderReference.Kind.MESSAGE) {
            throw new IllegalArgumentException("providerMessageReference has the wrong kind");
        }
        synchronized (pathLock) {
            refresh();
            return document.messages().stream()
                    .filter(message -> providerMessageReference.equals(
                            message.providerMessageReference()))
                    .findFirst();
        }
    }

    @Override
    public boolean storeInboundIfAbsent(ProviderEvent event, Message message) {
        validateInboundPair(event, message);
        synchronized (pathLock) {
            refresh();
            if (document.eventReceipts().stream()
                    .anyMatch(receipt -> receipt.eventReference().equals(event.eventReference()))) {
                return false;
            }
            if (document.messages().stream().anyMatch(existing ->
                    existing.id().equals(message.id())
                            || message.providerMessageReference()
                                    .equals(existing.providerMessageReference()))) {
                throw new IllegalStateException("Inbound message identity conflicts with stored data");
            }

            var next = document.withInbound(event, message);
            persist(next);
            document = next;
            return true;
        }
    }

    public boolean storeOutboundIfAbsent(Message message, IdempotencyRecord record) {
        var checkedMessage = Objects.requireNonNull(message, "message must not be null");
        var checkedRecord = Objects.requireNonNull(record, "record must not be null");
        if (checkedMessage.direction() != Message.Direction.OUTBOUND) {
            throw new IllegalArgumentException("message must be outbound");
        }
        if (!checkedRecord.messageId().equals(checkedMessage.id())) {
            throw new IllegalArgumentException("Idempotency record must reference the outbound message");
        }

        synchronized (pathLock) {
            refresh();
            var existingRecord = document.idempotencyRecords().stream()
                    .filter(candidate -> candidate.key().equals(checkedRecord.key()))
                    .findFirst();
            if (existingRecord.isPresent()) {
                var existingMessage = document.messages().stream()
                        .filter(candidate -> candidate.id().equals(checkedMessage.id()))
                        .findFirst();
                if (existingRecord.orElseThrow().equals(checkedRecord)
                        && existingMessage.filter(checkedMessage::equals).isPresent()) {
                    return false;
                }
                throw new IllegalStateException("Idempotency key conflicts with stored data");
            }
            if (document.messages().stream().anyMatch(existing ->
                    existing.id().equals(checkedMessage.id())
                            || (checkedMessage.providerMessageReference() != null
                                    && checkedMessage.providerMessageReference()
                                            .equals(existing.providerMessageReference())))) {
                throw new IllegalStateException("Outbound message identity conflicts with stored data");
            }

            var next = document.withOutbound(checkedMessage, checkedRecord);
            persist(next);
            document = next;
            return true;
        }
    }

    public Snapshot snapshot() {
        synchronized (pathLock) {
            refresh();
            return new Snapshot(
                    document.messages(),
                    document.eventReceipts(),
                    document.idempotencyRecords());
        }
    }

    @Override
    public void close() {
        // Each mutation is durably replaced before returning; there is no buffered state to flush.
    }

    private void persist(StoreDocument next) {
        try {
            writeDocument(storePath, next);
        } catch (IOException error) {
            throw new IllegalStateException("Could not write development message store", error);
        }
    }

    private void refresh() {
        try {
            document = readDocument(storePath);
        } catch (InvalidStoreDocument error) {
            throw new IllegalStateException("Invalid development message store");
        } catch (IOException error) {
            throw new IllegalStateException("Could not read development message store", error);
        }
    }

    private static StoreDocument readDocument(Path path) throws IOException, InvalidStoreDocument {
        try {
            return JSON.readValue(Files.readAllBytes(path), StoreDocument.class);
        } catch (RuntimeException | IOException error) {
            throw new InvalidStoreDocument();
        }
    }

    private static void writeDocument(Path path, StoreDocument value) throws IOException {
        var parent = path.getParent();
        if (parent == null) {
            throw new IOException("Store path has no parent directory");
        }
        Files.createDirectories(parent);
        var temporary = Files.createTempFile(parent, path.getFileName().toString(), ".tmp");
        try {
            var bytes = JSON.writerWithDefaultPrettyPrinter().writeValueAsBytes(value);
            Files.write(
                    temporary,
                    bytes,
                    StandardOpenOption.TRUNCATE_EXISTING,
                    StandardOpenOption.WRITE);
            try (var channel = FileChannel.open(temporary, StandardOpenOption.WRITE)) {
                channel.force(true);
            }
            try {
                Files.move(
                        temporary,
                        path,
                        StandardCopyOption.ATOMIC_MOVE,
                        StandardCopyOption.REPLACE_EXISTING);
            } catch (AtomicMoveNotSupportedException error) {
                throw new IOException("Atomic replacement is unavailable for the store path", error);
            }
        } finally {
            Files.deleteIfExists(temporary);
        }
    }

    private static void validateInboundPair(ProviderEvent event, Message message) {
        var checkedEvent = Objects.requireNonNull(event, "event must not be null");
        var checkedMessage = Objects.requireNonNull(message, "message must not be null");
        if (checkedMessage.direction() != Message.Direction.INBOUND
                || !checkedMessage.namespace().equals(checkedEvent.namespace())
                || !checkedMessage.providerEventReference()
                        .equals(checkedEvent.eventReference())
                || !checkedMessage.providerMessageReference()
                        .equals(checkedEvent.messageReference())
                || !checkedMessage.participantReference()
                        .equals(checkedEvent.participantReference())
                || !checkedMessage.content().equals(checkedEvent.content())
                || !checkedMessage.providerOccurredAt()
                        .equals(checkedEvent.providerOccurredAt())
                || !checkedMessage.serverReceivedAt().equals(checkedEvent.serverReceivedAt())) {
            throw new IllegalArgumentException("Event and message do not describe one inbound item");
        }
    }

    public enum Environment {
        DEVELOPMENT,
        PRODUCTION
    }

    public record IdempotencyRecord(
            String key, String requestFingerprint, String messageId, Instant recordedAt) {
        public IdempotencyRecord {
            key = required(key, "key");
            requestFingerprint = required(requestFingerprint, "requestFingerprint");
            messageId = required(messageId, "messageId");
            recordedAt = Objects.requireNonNull(recordedAt, "recordedAt must not be null");
        }
    }

    public record Snapshot(
            List<Message> messages,
            List<ProviderEvent> eventReceipts,
            List<IdempotencyRecord> idempotencyRecords) {
        public Snapshot {
            messages = List.copyOf(Objects.requireNonNull(messages, "messages must not be null"));
            eventReceipts = List.copyOf(
                    Objects.requireNonNull(eventReceipts, "eventReceipts must not be null"));
            idempotencyRecords = List.copyOf(Objects.requireNonNull(
                    idempotencyRecords, "idempotencyRecords must not be null"));
        }
    }

    private record StoreDocument(
            int version,
            List<Message> messages,
            List<ProviderEvent> eventReceipts,
            List<IdempotencyRecord> idempotencyRecords) {
        private StoreDocument {
            if (version != DOCUMENT_VERSION) {
                throw new IllegalArgumentException("Unsupported development store version");
            }
            messages = List.copyOf(Objects.requireNonNull(messages, "messages must not be null"));
            eventReceipts = List.copyOf(
                    Objects.requireNonNull(eventReceipts, "eventReceipts must not be null"));
            idempotencyRecords = List.copyOf(Objects.requireNonNull(
                    idempotencyRecords, "idempotencyRecords must not be null"));
            validateDocument(messages, eventReceipts, idempotencyRecords);
        }

        private static StoreDocument empty() {
            return new StoreDocument(DOCUMENT_VERSION, List.of(), List.of(), List.of());
        }

        private StoreDocument withInbound(ProviderEvent event, Message message) {
            var nextMessages = new java.util.ArrayList<>(messages);
            nextMessages.add(message);
            var nextEvents = new java.util.ArrayList<>(eventReceipts);
            nextEvents.add(event);
            return new StoreDocument(version, nextMessages, nextEvents, idempotencyRecords);
        }

        private StoreDocument withOutbound(Message message, IdempotencyRecord record) {
            var nextMessages = new java.util.ArrayList<>(messages);
            nextMessages.add(message);
            var nextRecords = new java.util.ArrayList<>(idempotencyRecords);
            nextRecords.add(record);
            return new StoreDocument(version, nextMessages, eventReceipts, nextRecords);
        }
    }

    private static void validateDocument(
            List<Message> messages,
            List<ProviderEvent> events,
            List<IdempotencyRecord> idempotencyRecords) {
        requireUnique(messages.stream().map(Message::id).toList(), "message IDs");
        requireUnique(
                messages.stream()
                        .map(Message::providerMessageReference)
                        .filter(Objects::nonNull)
                        .toList(),
                "provider message references");
        requireUnique(events.stream().map(ProviderEvent::eventReference).toList(), "event references");
        requireUnique(idempotencyRecords.stream().map(IdempotencyRecord::key).toList(),
                "idempotency keys");

        var messagesByEvent = messages.stream()
                .filter(message -> message.direction() == Message.Direction.INBOUND)
                .collect(java.util.stream.Collectors.toMap(
                        Message::providerEventReference, message -> message));
        if (messagesByEvent.size() != events.size()) {
            throw new IllegalArgumentException("Inbound messages and event receipts are incomplete");
        }
        for (var event : events) {
            var message = messagesByEvent.get(event.eventReference());
            if (message == null) {
                throw new IllegalArgumentException("Event receipt has no inbound message");
            }
            validateInboundPair(event, message);
        }

        var messagesById = messages.stream().collect(
                java.util.stream.Collectors.toMap(Message::id, message -> message));
        var idempotencyTargets = idempotencyRecords.stream()
                .map(IdempotencyRecord::messageId)
                .toList();
        requireUnique(idempotencyTargets, "idempotency message targets");
        if (idempotencyTargets.stream().anyMatch(messageId -> {
            var target = messagesById.get(messageId);
            return target == null || target.direction() != Message.Direction.OUTBOUND;
        })) {
            throw new IllegalArgumentException(
                    "Idempotency record must reference a unique outbound message");
        }
        var outboundMessageIds = messages.stream()
                .filter(message -> message.direction() == Message.Direction.OUTBOUND)
                .map(Message::id)
                .collect(java.util.stream.Collectors.toSet());
        if (!outboundMessageIds.equals(new HashSet<>(idempotencyTargets))) {
            throw new IllegalArgumentException(
                    "Every outbound message must have one idempotency record");
        }
    }

    private static <T> void requireUnique(List<T> values, String field) {
        Set<T> unique = new HashSet<>(values);
        if (unique.size() != values.size()) {
            throw new IllegalArgumentException("Duplicate " + field);
        }
    }

    private static String required(String value, String field) {
        var checked = Objects.requireNonNull(value, field + " must not be null").trim();
        if (checked.isEmpty()) {
            throw new IllegalArgumentException(field + " must not be blank");
        }
        return checked;
    }

    private static final class InvalidStoreDocument extends Exception {}
}
