package pt.elpesclinic.messaging.kernel;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotEquals;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.time.Instant;
import org.junit.jupiter.api.Test;
import pt.elpesclinic.messaging.domain.Message;
import pt.elpesclinic.messaging.domain.MessageNormalizer;
import pt.elpesclinic.messaging.domain.MessagingChannel;
import pt.elpesclinic.messaging.domain.ProviderEvent;
import pt.elpesclinic.messaging.domain.ProviderNamespace;
import pt.elpesclinic.messaging.domain.ProviderReference;

class MessageNormalizationTest {
    private static final Instant REFERENCE_TIME = Instant.parse("2026-09-24T10:00:00Z");

    @Test
    void normalizesInboundTextWithoutLosingOpaqueReferencesContentOrInstants() {
        var namespace = new ProviderNamespace("meta", MessagingChannel.WHATSAPP, "connection-alpha");
        var event = ProviderEvent.inboundText(
                ProviderReference.event(namespace, "event-opaque-17"),
                ProviderReference.message(namespace, "message-opaque-17"),
                ProviderReference.participant(namespace, "participant-opaque-17"),
                "Fictional appointment question",
                REFERENCE_TIME.minusSeconds(45),
                REFERENCE_TIME);

        var message = MessageNormalizer.normalizeInboundText(
                "local-message-17", "conversation-alpha", event);

        assertEquals("local-message-17", message.id());
        assertEquals("conversation-alpha", message.conversationId());
        assertEquals(namespace, message.namespace());
        assertEquals(event.eventReference(), message.providerEventReference());
        assertEquals(event.messageReference(), message.providerMessageReference());
        assertEquals(event.participantReference(), message.participantReference());
        assertEquals("Fictional appointment question", message.content());
        assertEquals(Message.Direction.INBOUND, message.direction());
        assertEquals(Message.Type.TEXT, message.type());
        assertEquals(Message.Status.RECEIVED, message.status());
        assertEquals(REFERENCE_TIME.minusSeconds(45), message.providerOccurredAt());
        assertEquals(REFERENCE_TIME, message.serverReceivedAt());
    }

    @Test
    void equalOpaqueIdsRemainUnrelatedAcrossProviderChannelAndConnectionNamespaces() {
        var base = new ProviderNamespace("meta", MessagingChannel.WHATSAPP, "connection-alpha");
        var otherProvider =
                new ProviderNamespace("mock", MessagingChannel.WHATSAPP, "connection-alpha");
        var otherChannel =
                new ProviderNamespace("meta", MessagingChannel.INSTAGRAM, "connection-alpha");
        var otherConnection =
                new ProviderNamespace("meta", MessagingChannel.WHATSAPP, "connection-beta");

        assertAllReferenceKindsStayNamespaced(base, otherProvider);
        assertAllReferenceKindsStayNamespaced(base, otherChannel);
        assertAllReferenceKindsStayNamespaced(base, otherConnection);
    }

    @Test
    void lateProviderChronologyDoesNotRewriteImmutableServerReceiptTime() {
        var namespace = new ProviderNamespace("meta", MessagingChannel.WHATSAPP, "connection-alpha");
        var newerEvent = ProviderEvent.inboundText(
                ProviderReference.event(namespace, "event-newer"),
                ProviderReference.message(namespace, "message-newer"),
                ProviderReference.participant(namespace, "participant-fictional"),
                "Fictional newer message",
                REFERENCE_TIME.minusSeconds(30),
                REFERENCE_TIME);
        var lateEvent = ProviderEvent.inboundText(
                ProviderReference.event(namespace, "event-late"),
                ProviderReference.message(namespace, "message-late"),
                ProviderReference.participant(namespace, "participant-fictional"),
                "Fictional late message",
                REFERENCE_TIME.minusSeconds(600),
                REFERENCE_TIME.plusSeconds(60));

        var newer = MessageNormalizer.normalizeInboundText(
                "local-message-newer", "conversation-alpha", newerEvent);
        var late = MessageNormalizer.normalizeInboundText(
                "local-message-late", "conversation-alpha", lateEvent);

        assertTrue(late.providerOccurredAt().isBefore(newer.providerOccurredAt()));
        assertTrue(late.serverReceivedAt().isAfter(newer.serverReceivedAt()));
        assertEquals(REFERENCE_TIME.minusSeconds(600), late.providerOccurredAt());
        assertEquals(REFERENCE_TIME.plusSeconds(60), late.serverReceivedAt());
        assertNotEquals(late.providerOccurredAt(), late.serverReceivedAt());
    }

    @Test
    void rejectsReferencesPlacedInTheWrongMessageSlots() {
        var namespace = new ProviderNamespace("meta", MessagingChannel.WHATSAPP, "connection-alpha");
        var participant = ProviderReference.participant(namespace, "participant-fictional");

        assertThrows(
                IllegalArgumentException.class,
                () -> new Message(
                        "local-message-17",
                        "conversation-alpha",
                        namespace,
                        participant,
                        participant,
                        participant,
                        Message.Direction.INBOUND,
                        Message.Type.TEXT,
                        "Fictional text",
                        Message.Status.RECEIVED,
                        REFERENCE_TIME.minusSeconds(30),
                        REFERENCE_TIME));
    }

    @Test
    void representsUnconfirmedOutboundMessagesWithoutInventingProviderData() {
        var namespace = new ProviderNamespace("meta", MessagingChannel.WHATSAPP, "connection-alpha");
        var participant = ProviderReference.participant(namespace, "participant-fictional");

        for (var status : new Message.Status[] {Message.Status.PENDING, Message.Status.UNKNOWN}) {
            var message = new Message(
                    "local-message-" + status.name().toLowerCase(),
                    "conversation-alpha",
                    namespace,
                    null,
                    null,
                    participant,
                    Message.Direction.OUTBOUND,
                    Message.Type.TEXT,
                    "Fictional outbound text",
                    status,
                    null,
                    REFERENCE_TIME);

            assertNull(message.providerEventReference());
            assertNull(message.providerMessageReference());
            assertNull(message.providerOccurredAt());
            assertEquals(REFERENCE_TIME, message.serverReceivedAt());
        }
    }

    @Test
    void inboundMessagesStillRequireCompleteProviderReferencesAndChronology() {
        var namespace = new ProviderNamespace("meta", MessagingChannel.WHATSAPP, "connection-alpha");

        assertThrows(
                NullPointerException.class,
                () -> new Message(
                        "local-message-17",
                        "conversation-alpha",
                        namespace,
                        null,
                        null,
                        ProviderReference.participant(namespace, "participant-fictional"),
                        Message.Direction.INBOUND,
                        Message.Type.TEXT,
                        "Fictional inbound text",
                        Message.Status.RECEIVED,
                        null,
                        REFERENCE_TIME));
    }

    private static void assertAllReferenceKindsStayNamespaced(
            ProviderNamespace first, ProviderNamespace second) {
        assertNotEquals(
                ProviderReference.participant(first, "opaque-shared"),
                ProviderReference.participant(second, "opaque-shared"));
        assertNotEquals(
                ProviderReference.event(first, "opaque-shared"),
                ProviderReference.event(second, "opaque-shared"));
        assertNotEquals(
                ProviderReference.message(first, "opaque-shared"),
                ProviderReference.message(second, "opaque-shared"));
    }
}
