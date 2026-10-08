package pt.elpesclinic.messaging.storage;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;
import static java.nio.charset.StandardCharsets.UTF_8;
import static java.util.concurrent.TimeUnit.SECONDS;
import static java.util.stream.Collectors.toSet;
import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.io.IOException;
import java.lang.reflect.Proxy;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Instant;
import java.util.List;
import java.util.Set;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.function.Consumer;
import java.util.stream.Stream;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.MethodSource;
import pt.elpesclinic.messaging.domain.Message;
import pt.elpesclinic.messaging.domain.MessagingChannel;
import pt.elpesclinic.messaging.domain.ProviderEvent;
import pt.elpesclinic.messaging.domain.ProviderNamespace;
import pt.elpesclinic.messaging.domain.ProviderReference;

class JsonDevelopmentMessageStoreTest {
    private static final Instant PROVIDER_OCCURRED_AT =
            Instant.parse("2026-09-24T09:15:30Z");
    private static final Instant SERVER_RECEIVED_AT =
            Instant.parse("2026-09-24T09:15:31Z");
    private static final Instant IDEMPOTENCY_RECORDED_AT =
            Instant.parse("2026-09-24T09:15:32Z");

    @TempDir Path temporaryDirectory;

    @Test
    void restartPreservesNormalizedMessagesEventReceiptsAndIdempotencyRecordsExactly() {
        var storePath = temporaryDirectory.resolve("messaging-store.json");
        var inbound = inbound("restart");
        var outbound = outbound("restart");
        var idempotency = new JsonDevelopmentMessageStore.IdempotencyRecord(
                "idempotency-restart",
                "sha256:fictional-request-restart",
                outbound.id(),
                IDEMPOTENCY_RECORDED_AT);

        try (var store = developmentStore(storePath)) {
            assertTrue(store.storeInboundIfAbsent(inbound.event(), inbound.message()));
            assertTrue(store.storeOutboundIfAbsent(outbound, idempotency));
        }

        try (var restarted = developmentStore(storePath)) {
            assertEquals(inbound.message(), restarted.findMessage(inbound.message().id()).orElseThrow());
            assertEquals(outbound, restarted.findMessage(outbound.id()).orElseThrow());
            assertEquals(
                    inbound.message(),
                    restarted
                            .findByProviderReference(inbound.message().providerMessageReference())
                            .orElseThrow());
            assertEquals(
                    List.of(inbound.message(), outbound), restarted.snapshot().messages());
            assertEquals(
                    List.of(inbound.event()), restarted.snapshot().eventReceipts());
            assertEquals(
                    List.of(idempotency), restarted.snapshot().idempotencyRecords());
        }
    }

    @ParameterizedTest(name = "invalid document {0}")
    @MethodSource("invalidDocuments")
    void malformedOrPartiallyWrittenJsonFailsWithoutReplacingTheFile(
            String description, byte[] invalidDocument) throws IOException {
        var storePath = temporaryDirectory.resolve(description + ".json");
        Files.write(storePath, invalidDocument);

        var failure = assertThrows(
                IllegalStateException.class,
                () -> developmentStore(storePath));

        assertTrue(failure.getMessage().contains("Invalid development message store"));
        assertArrayEquals(invalidDocument, Files.readAllBytes(storePath));
    }

    @Test
    void concurrentWritesSerializeWithoutLosingEitherUpdate() throws Exception {
        var storePath = temporaryDirectory.resolve("messaging-store.json");
        var first = inbound("concurrent-a");
        var second = inbound("concurrent-b");
        var ready = new CountDownLatch(2);
        var start = new CountDownLatch(1);

        try (var store = developmentStore(storePath);
                var executor = Executors.newFixedThreadPool(2)) {
            Future<Boolean> firstWrite = executor.submit(() -> {
                ready.countDown();
                assertTrue(start.await(5, SECONDS));
                return store.storeInboundIfAbsent(first.event(), first.message());
            });
            Future<Boolean> secondWrite = executor.submit(() -> {
                ready.countDown();
                assertTrue(start.await(5, SECONDS));
                return store.storeInboundIfAbsent(second.event(), second.message());
            });

            assertTrue(ready.await(5, SECONDS));
            start.countDown();
            assertTrue(firstWrite.get(5, SECONDS));
            assertTrue(secondWrite.get(5, SECONDS));
        }

        try (var restarted = developmentStore(storePath)) {
            assertEquals(
                    Set.of(first.message(), second.message()),
                    Set.copyOf(restarted.snapshot().messages()));
            assertEquals(
                    Set.of(first.event(), second.event()),
                    Set.copyOf(restarted.snapshot().eventReceipts()));
        }
    }

    @Test
    void independentlyOpenedHandlesShareOneSerializedViewWithoutLostUpdates() throws Exception {
        var storePath = temporaryDirectory.resolve("shared-messaging-store.json");
        var first = inbound("shared-a");
        var second = inbound("shared-b");
        var ready = new CountDownLatch(2);
        var start = new CountDownLatch(1);

        try (var firstHandle = developmentStore(storePath);
                var secondHandle = developmentStore(storePath);
                var executor = Executors.newFixedThreadPool(2)) {
            var firstWrite = executor.submit(() -> {
                ready.countDown();
                assertTrue(start.await(5, SECONDS));
                return firstHandle.storeInboundIfAbsent(first.event(), first.message());
            });
            var secondWrite = executor.submit(() -> {
                ready.countDown();
                assertTrue(start.await(5, SECONDS));
                return secondHandle.storeInboundIfAbsent(second.event(), second.message());
            });

            assertTrue(ready.await(5, SECONDS));
            start.countDown();
            assertTrue(firstWrite.get(5, SECONDS));
            assertTrue(secondWrite.get(5, SECONDS));
        }

        try (var restarted = developmentStore(storePath)) {
            assertEquals(Set.of(first.message(), second.message()),
                    Set.copyOf(restarted.snapshot().messages()));
            assertEquals(Set.of(first.event(), second.event()),
                    Set.copyOf(restarted.snapshot().eventReceipts()));
        }
    }

    @Test
    void rejectsSemanticallyCorruptCompleteDocumentsWithoutReplacingThem() throws Exception {
        assertSemanticCorruptionRejected("duplicate-message", document -> {
            var messages = document.withArray("messages");
            messages.add(messages.get(0).deepCopy());
        });
        assertSemanticCorruptionRejected(
                "event-without-message", document -> document.withArray("messages").removeAll());
        assertSemanticCorruptionRejected("unknown-idempotency-message", document -> {
            var record = (ObjectNode) document.withArray("idempotencyRecords").get(0);
            record.put("messageId", "missing-fictional-message");
        });
        assertSemanticCorruptionRejected("idempotency-targets-inbound", document -> {
            var inboundMessage = document.withArray("messages").get(0);
            var record = (ObjectNode) document.withArray("idempotencyRecords").get(0);
            record.put("messageId", inboundMessage.get("id").asText());
        });
        assertSemanticCorruptionRejected(
                "outbound-missing-idempotency",
                document -> document.withArray("idempotencyRecords").removeAll());
        assertSemanticCorruptionRejected("duplicate-idempotency-target", document -> {
            var records = document.withArray("idempotencyRecords");
            var duplicate = (ObjectNode) records.get(0).deepCopy();
            duplicate.put("key", "second-fictional-idempotency-key");
            duplicate.put("requestFingerprint", "sha256:second-fictional-request");
            records.add(duplicate);
        });
    }

    @Test
    void inboundEventReceiptAndMessageAreAlwaysVisibleAsOneAtomicCommit() throws Exception {
        var storePath = temporaryDirectory.resolve("messaging-store.json");
        var writeSequence = new AtomicInteger();

        try (var store = developmentStore(storePath);
                var executor = Executors.newSingleThreadExecutor()) {
            Future<?> writer = executor.submit(() -> {
                for (int index = 0; index < 128; index++) {
                    var inbound = inbound("atomic-" + writeSequence.incrementAndGet());
                    assertTrue(store.storeInboundIfAbsent(inbound.event(), inbound.message()));
                }
            });

            do {
                assertCompleteInboundPairs(store.snapshot());
                try (var diskObserver = developmentStore(storePath)) {
                    assertCompleteInboundPairs(diskObserver.snapshot());
                }
            } while (!writer.isDone());

            writer.get(5, SECONDS);
            assertCompleteInboundPairs(store.snapshot());
            assertEquals(128, store.snapshot().messages().size());
            assertEquals(128, store.snapshot().eventReceipts().size());
        }
    }

    @Test
    void productionRefusalHappensBeforeAnyStoreFileIsOpenedOrCreated() throws IOException {
        var existingTrap = temporaryDirectory.resolve("existing-invalid-store.json");
        var trapBytes = "{\"mustNotBeRead\":".getBytes(UTF_8);
        Files.write(existingTrap, trapBytes);
        var absentParent = temporaryDirectory.resolve("must-not-be-created");
        var absentStore = absentParent.resolve("messaging-store.json");
        var pathThatFailsOnAccess = pathThatFailsOnAccess();

        var accessFailure = assertThrows(
                IllegalStateException.class,
                () -> JsonDevelopmentMessageStore.open(
                        pathThatFailsOnAccess,
                        JsonDevelopmentMessageStore.Environment.PRODUCTION));
        var existingFailure = assertThrows(
                IllegalStateException.class,
                () -> JsonDevelopmentMessageStore.open(
                        existingTrap, JsonDevelopmentMessageStore.Environment.PRODUCTION));
        var absentFailure = assertThrows(
                IllegalStateException.class,
                () -> JsonDevelopmentMessageStore.open(
                        absentStore, JsonDevelopmentMessageStore.Environment.PRODUCTION));

        assertEquals(
                "Development JSON message store is unavailable in production",
                accessFailure.getMessage());
        assertEquals(accessFailure.getMessage(), existingFailure.getMessage());
        assertEquals(existingFailure.getMessage(), absentFailure.getMessage());
        assertArrayEquals(trapBytes, Files.readAllBytes(existingTrap));
        assertFalse(Files.exists(absentParent));
    }

    @Test
    void messageControlledValuesNeverChangeTheConfiguredStorePath() throws IOException {
        var fixedStorePath = temporaryDirectory.resolve("messaging-store.json");
        var inputControlledPath = temporaryDirectory.resolve("message-controlled.json");
        var inbound = inbound(inputControlledPath.toString());

        try (var store = developmentStore(fixedStorePath)) {
            assertTrue(store.storeInboundIfAbsent(inbound.event(), inbound.message()));
        }

        assertTrue(Files.isRegularFile(fixedStorePath));
        assertFalse(Files.exists(inputControlledPath));
        try (var paths = Files.list(temporaryDirectory)) {
            assertEquals(List.of(fixedStorePath), paths.toList());
        }
        try (var restarted = developmentStore(fixedStorePath)) {
            assertEquals(inbound.message(), restarted.findMessage(inbound.message().id()).orElseThrow());
        }
    }

    private static JsonDevelopmentMessageStore developmentStore(Path path) {
        return JsonDevelopmentMessageStore.open(
                path, JsonDevelopmentMessageStore.Environment.DEVELOPMENT);
    }

    private static Path pathThatFailsOnAccess() {
        return (Path) Proxy.newProxyInstance(
                JsonDevelopmentMessageStoreTest.class.getClassLoader(),
                new Class<?>[] {Path.class},
                (proxy, method, arguments) -> {
                    throw new AssertionError("Production mode touched the store path via " + method.getName());
                });
    }

    private static void assertCompleteInboundPairs(JsonDevelopmentMessageStore.Snapshot snapshot) {
        var receiptReferences = snapshot.eventReceipts().stream()
                .map(ProviderEvent::eventReference)
                .collect(toSet());
        var messageEventReferences = snapshot.messages().stream()
                .map(Message::providerEventReference)
                .collect(toSet());

        assertEquals(receiptReferences, messageEventReferences);
    }

    private static InboundFixture inbound(String suffix) {
        var namespace =
                new ProviderNamespace("mock-meta", MessagingChannel.WHATSAPP, "clinic-fictional");
        var eventReference = ProviderReference.event(namespace, "event-" + suffix);
        var messageReference = ProviderReference.message(namespace, "provider-message-" + suffix);
        var participantReference =
                ProviderReference.participant(namespace, "participant-fictional-" + suffix);
        var event = ProviderEvent.inboundText(
                eventReference,
                messageReference,
                participantReference,
                "Fictional test message " + suffix,
                PROVIDER_OCCURRED_AT,
                SERVER_RECEIVED_AT);
        var message = new Message(
                suffix,
                "conversation-fictional-" + suffix,
                namespace,
                eventReference,
                messageReference,
                participantReference,
                Message.Direction.INBOUND,
                Message.Type.TEXT,
                event.content(),
                Message.Status.RECEIVED,
                PROVIDER_OCCURRED_AT,
                SERVER_RECEIVED_AT);
        return new InboundFixture(event, message);
    }

    private static Message outbound(String suffix) {
        var namespace =
                new ProviderNamespace("mock-meta", MessagingChannel.WHATSAPP, "clinic-fictional");
        return new Message(
                "outbound-" + suffix,
                "conversation-fictional-" + suffix,
                namespace,
                null,
                null,
                ProviderReference.participant(namespace, "participant-fictional-" + suffix),
                Message.Direction.OUTBOUND,
                Message.Type.TEXT,
                "Fictional outbound message " + suffix,
                Message.Status.PENDING,
                null,
                SERVER_RECEIVED_AT);
    }

    private void assertSemanticCorruptionRejected(
            String name, Consumer<ObjectNode> corruption) throws Exception {
        var storePath = temporaryDirectory.resolve(name + ".json");
        var inbound = inbound(name);
        var outbound = outbound(name);
        var idempotency = new JsonDevelopmentMessageStore.IdempotencyRecord(
                "idempotency-" + name,
                "sha256:fictional-" + name,
                outbound.id(),
                IDEMPOTENCY_RECORDED_AT);
        try (var store = developmentStore(storePath)) {
            assertTrue(store.storeInboundIfAbsent(inbound.event(), inbound.message()));
            assertTrue(store.storeOutboundIfAbsent(outbound, idempotency));
        }

        var mapper = new ObjectMapper();
        var document = (ObjectNode) mapper.readTree(Files.readAllBytes(storePath));
        corruption.accept(document);
        var corruptedBytes = mapper.writeValueAsBytes(document);
        Files.write(storePath, corruptedBytes);

        var failure = assertThrows(IllegalStateException.class, () -> developmentStore(storePath));
        assertTrue(failure.getMessage().contains("Invalid development message store"));
        assertArrayEquals(corruptedBytes, Files.readAllBytes(storePath));
    }

    private static Stream<Object[]> invalidDocuments() {
        return Stream.of(
                new Object[] {"malformed", "{not-json}".getBytes(UTF_8)},
                new Object[] {"partially-written", "{\"messages\":[".getBytes(UTF_8)},
                new Object[] {
                    "missing-required-section",
                    "{\"version\":1,\"messages\":[],\"eventReceipts\":[]}"
                            .getBytes(UTF_8)
                },
                new Object[] {
                    "unknown-section",
                    ("{\"version\":1,\"messages\":[],\"eventReceipts\":[],"
                                    + "\"idempotencyRecords\":[],\"unexpected\":true}")
                            .getBytes(UTF_8)
                },
                new Object[] {
                    "unsupported-version",
                    ("{\"version\":2,\"messages\":[],\"eventReceipts\":[],"
                                    + "\"idempotencyRecords\":[]}")
                            .getBytes(UTF_8)
                });
    }

    private record InboundFixture(ProviderEvent event, Message message) {}
}
