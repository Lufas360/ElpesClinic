package pt.elpesclinic.messaging.webhook;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.time.Instant;
import java.util.ArrayList;
import java.util.HexFormat;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.Set;
import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;
import org.junit.jupiter.api.Test;
import pt.elpesclinic.messaging.domain.ChannelConnection;
import pt.elpesclinic.messaging.domain.Message;
import pt.elpesclinic.messaging.domain.MessagingCapability;
import pt.elpesclinic.messaging.domain.MessagingChannel;
import pt.elpesclinic.messaging.domain.ProviderEvent;
import pt.elpesclinic.messaging.domain.ProviderReference;
import pt.elpesclinic.messaging.port.MessageStore;

final class MetaWebhookSecurityTest {
    private static final Instant FROZEN_NOW = Instant.parse("2026-09-24T10:15:30Z");
    private static final byte[] APP_SECRET = "fictional-webhook-secret".getBytes(StandardCharsets.UTF_8);
    private static final String KNOWN_ASSET_ID = "phone-asset-fictional-001";
    private static final String UNKNOWN_ASSET_ID = "phone-asset-fictional-999";

    @Test
    void rejectsMissingMalformedAndIncorrectSignaturesBeforeAnySideEffect() {
        byte[] rawBody = rawBody(KNOWN_ASSET_ID, "provider-message-fictional-001");
        List<String> rejectedSignatures = new ArrayList<>();
        rejectedSignatures.add(null);
        rejectedSignatures.add("");
        rejectedSignatures.add("sha256=");
        rejectedSignatures.add("sha256=not-hex");
        rejectedSignatures.add("sha256=00");
        rejectedSignatures.add("sha1=" + "00".repeat(32));
        rejectedSignatures.add("sha256=" + "00".repeat(32));
        rejectedSignatures.add("sha256=" + "00".repeat(33));

        for (String signature : rejectedSignatures) {
            var fixture = Fixture.withKnownAsset();

            var result = fixture.handler.handle(rawBody, signature, FROZEN_NOW);

            assertEquals(WebhookHandlingResult.Status.REJECTED, result.status());
            assertEquals(0, fixture.parser.calls, "the untrusted body must not be parsed");
            assertEquals(0, fixture.resolver.calls, "assets must not be resolved");
            assertEquals(0, fixture.store.storeCalls, "nothing must be persisted");
        }
    }

    @Test
    void verifiesTheHmacOverExactRawBytesAndSafelyRejectsMalformedDigests() {
        byte[] original = ("{\n"
                        + "  \"asset\": \""
                        + KNOWN_ASSET_ID
                        + "\",\n"
                        + "  \"message\": \"provider-message-fictional-001\"\n"
                        + "}")
                .getBytes(StandardCharsets.UTF_8);
        byte[] equivalentReserialized = ("{\"asset\":\""
                        + KNOWN_ASSET_ID
                        + "\",\"message\":\"provider-message-fictional-001\"}")
                .getBytes(StandardCharsets.UTF_8);
        var verifier = new MetaWebhookSignatureVerifier(APP_SECRET);
        String originalSignature = sign(original);

        assertTrue(verifier.isValid(original, originalSignature));
        assertFalse(verifier.isValid(equivalentReserialized, originalSignature));
        assertFalse(verifier.isValid(original, "sha256=not-hex"));
        assertFalse(verifier.isValid(original, "sha256=" + "00".repeat(31)));
        assertFalse(verifier.isValid(original, "sha256=" + "00".repeat(33)));
    }

    @Test
    void acceptsEveryExplicitlyConfiguredRotationSecretAndRejectsOthers() {
        var previousSecret = "fictional-previous-secret".getBytes(StandardCharsets.UTF_8);
        var unknownSecret = "fictional-unknown-secret".getBytes(StandardCharsets.UTF_8);
        var rawBody = rawBody(KNOWN_ASSET_ID, "provider-message-fictional-rotation");
        var verifier = new MetaWebhookSignatureVerifier(List.of(APP_SECRET, previousSecret));

        assertTrue(verifier.isValid(rawBody, sign(rawBody, APP_SECRET)));
        assertTrue(verifier.isValid(rawBody, sign(rawBody, previousSecret)));
        assertFalse(verifier.isValid(rawBody, sign(rawBody, unknownSecret)));
    }

    @Test
    void correctlySignedUnknownPhoneAssetPersistsNothingAndDoesNotFetchFromProvider() {
        byte[] rawBody = rawBody(UNKNOWN_ASSET_ID, "provider-message-fictional-002");
        var fixture = Fixture.withoutKnownAssets();

        var result = fixture.handler.handle(rawBody, sign(rawBody), FROZEN_NOW);

        assertEquals(WebhookHandlingResult.Status.IGNORED_UNKNOWN_ASSET, result.status());
        assertEquals(1, fixture.parser.calls);
        assertEquals(1, fixture.resolver.calls);
        assertEquals(0, fixture.store.storeCalls);
        assertTrue(fixture.store.persistedMessages.isEmpty());
    }

    @Test
    void partialBatchFailureIsRetryableAndRetryPersistsEveryMemberExactlyOnce() {
        byte[] rawBody = rawBody(KNOWN_ASSET_ID, "provider-message-fictional-101");
        var first = member("webhook-member-fictional-101", "provider-message-fictional-101");
        var duplicateFirst = member("webhook-member-fictional-duplicate", "provider-message-fictional-101");
        var second = member("webhook-member-fictional-102", "provider-message-fictional-102");
        var fixture = Fixture.withKnownAsset(List.of(first, duplicateFirst, second));
        fixture.store.failOnceForProviderMessage("provider-message-fictional-102");

        var firstAttempt = fixture.handler.handle(rawBody, sign(rawBody), FROZEN_NOW);
        var retry = fixture.handler.handle(rawBody, sign(rawBody), FROZEN_NOW);

        assertEquals(WebhookHandlingResult.Status.RETRYABLE_FAILURE, firstAttempt.status());
        assertEquals(WebhookHandlingResult.Status.ACCEPTED, retry.status());
        assertEquals(
                List.of("provider-message-fictional-101", "provider-message-fictional-102"),
                fixture.store.persistedMessages.values().stream()
                        .map(message -> message.providerMessageReference().externalId())
                        .toList());
        assertEquals(1, fixture.store.persistCount("provider-message-fictional-101"));
        assertEquals(1, fixture.store.persistCount("provider-message-fictional-102"));
    }

    @Test
    void mixedAssetBatchPersistsConfiguredMembersAndIgnoresUnknownMembers() {
        var known = member("webhook-member-fictional-known", "provider-message-fictional-known");
        var unknown = new WebhookMember(
                UNKNOWN_ASSET_ID,
                "webhook-member-fictional-unknown",
                "message-local-fictional-unknown",
                "conversation-fictional-unknown",
                "provider-message-fictional-unknown",
                "participant-fictional-unknown",
                "Mensagem fictícia desconhecida.",
                Instant.parse("2026-09-24T10:14:00Z"));
        var fixture = Fixture.withKnownAsset(List.of(known, unknown));
        var rawBody = rawBody(KNOWN_ASSET_ID, known.providerMessageId());

        var result = fixture.handler.handle(rawBody, sign(rawBody), FROZEN_NOW);

        assertEquals(WebhookHandlingResult.Status.ACCEPTED, result.status());
        assertEquals(2, fixture.resolver.calls);
        assertEquals(
                List.of(known.providerMessageId()),
                fixture.store.persistedMessages.values().stream()
                        .map(message -> message.providerMessageReference().externalId())
                        .toList());
    }

    @Test
    void strictParserAcceptsTheExpectedWhatsAppTextShapeAndRejectsUntrustedVariants() {
        var parser = new StrictMetaWebhookPayloadParser(16_384);
        var valid = officialTextPayload();

        var members = parser.parse(valid.getBytes(StandardCharsets.UTF_8)).members();

        assertEquals(1, members.size());
        var member = members.getFirst();
        assertEquals(KNOWN_ASSET_ID, member.assetId());
        assertEquals("provider-message-fictional-301", member.providerMessageId());
        assertEquals("participant-fictional-301", member.participantId());
        assertEquals("Mensagem fictícia do webhook.", member.content());
        assertEquals(Instant.parse("2026-09-24T10:14:00Z"), member.providerOccurredAt());
        assertFalse(member.messageId().isBlank());
        assertFalse(member.conversationId().isBlank());

        var replyWithContext = valid.replace(
                "\"from\":\"participant-fictional-301\"",
                "\"context\":{\"from\":\"participant-fictional-business\","
                        + "\"id\":\"provider-message-fictional-parent\"},"
                        + "\"from\":\"participant-fictional-301\"");
        assertEquals(
                1,
                parser.parse(replyWithContext.getBytes(StandardCharsets.UTF_8))
                        .members()
                        .size());
        var unknownNestedContext = replyWithContext.replace(
                "{\"from\":\"participant-fictional-business\","
                        + "\"id\":\"provider-message-fictional-parent\"}",
                "{\"unexpected\":true}");
        var nestedRejection =
                parser.parse(unknownNestedContext.getBytes(StandardCharsets.UTF_8));
        assertTrue(nestedRejection.members().isEmpty());
        assertEquals(1, nestedRejection.rejectedMembers());
        var unsupported = parser.parse(valid.replace("\"type\":\"text\"", "\"type\":\"image\"")
                .getBytes(StandardCharsets.UTF_8));
        assertTrue(unsupported.members().isEmpty());
        assertEquals(1, unsupported.rejectedMembers());

        for (var invalid : List.of(
                valid + "{}",
                valid.replaceFirst("\\{", "{\"unexpected\":true,"),
                valid.replace("\"whatsapp_business_account\"", "\"page\""),
                valid.replace(
                        "\"phone_number_id\":\"" + KNOWN_ASSET_ID + "\"",
                        "\"phone_number_id\":\"" + KNOWN_ASSET_ID
                                + "\",\"phone_number_id\":\"duplicate\""))) {
            assertThrows(
                    InvalidWebhookPayloadException.class,
                    () -> parser.parse(invalid.getBytes(StandardCharsets.UTF_8)));
        }
    }

    @Test
    void malformedMemberDoesNotPreventValidMemberFromBeingDurablyAccepted() {
        var validMessage = textMessageJson("provider-message-fictional-401");
        var invalidMessage = "{\"from\":\"participant-fictional-402\","
                + "\"id\":\"provider-message-fictional-402\","
                + "\"timestamp\":\"1790244840\",\"type\":\"image\","
                + "\"image\":{\"id\":\"media-fictional-402\"}}";
        var rawBody = officialPayload(validMessage + "," + invalidMessage)
                .getBytes(StandardCharsets.UTF_8);
        var resolver = new RecordingAssetResolver(Map.of(KNOWN_ASSET_ID, knownConnection()));
        var store = new RecordingMessageStore();
        var handler = new MetaWebhookHandler(
                new MetaWebhookSignatureVerifier(APP_SECRET),
                new StrictMetaWebhookPayloadParser(16_384),
                resolver,
                store);

        var result = handler.handle(rawBody, sign(rawBody), FROZEN_NOW);

        assertEquals(WebhookHandlingResult.Status.ACCEPTED, result.status());
        assertEquals(1, store.persistedMessages.size());
        assertEquals(1, store.persistCount("provider-message-fictional-401"));
    }

    @Test
    void malformedLaterEntryDoesNotDiscardEarlierValidEntry() {
        var validEntry = officialEntry(textMessageJson("provider-message-fictional-501"));
        var malformedEntry = "{\"changes\":[]}";
        var rawBody = officialEnvelope(validEntry + "," + malformedEntry)
                .getBytes(StandardCharsets.UTF_8);
        var resolver = new RecordingAssetResolver(Map.of(KNOWN_ASSET_ID, knownConnection()));
        var store = new RecordingMessageStore();
        var handler = new MetaWebhookHandler(
                new MetaWebhookSignatureVerifier(APP_SECRET),
                new StrictMetaWebhookPayloadParser(16_384),
                resolver,
                store);

        var result = handler.handle(rawBody, sign(rawBody), FROZEN_NOW);

        assertEquals(WebhookHandlingResult.Status.ACCEPTED, result.status());
        assertEquals(1, store.persistCount("provider-message-fictional-501"));
    }

    @Test
    void correctlySignedUnsupportedOnlyNotificationIsSafelyAcknowledged() {
        var unsupported = "{\"from\":\"participant-fictional-601\","
                + "\"id\":\"provider-message-fictional-601\","
                + "\"timestamp\":\"1790244840\",\"type\":\"image\","
                + "\"image\":{\"id\":\"media-fictional-601\"}}";
        var rawBody = officialPayload(unsupported).getBytes(StandardCharsets.UTF_8);
        var resolver = new RecordingAssetResolver(Map.of(KNOWN_ASSET_ID, knownConnection()));
        var store = new RecordingMessageStore();
        var handler = new MetaWebhookHandler(
                new MetaWebhookSignatureVerifier(APP_SECRET),
                new StrictMetaWebhookPayloadParser(16_384),
                resolver,
                store);

        var result = handler.handle(rawBody, sign(rawBody), FROZEN_NOW);

        assertEquals(WebhookHandlingResult.Status.ACCEPTED, result.status());
        assertEquals(0, store.storeCalls);
        assertTrue(store.persistedMessages.isEmpty());
    }

    private static WebhookMember member(String memberId, String providerMessageId) {
        return new WebhookMember(
                KNOWN_ASSET_ID,
                memberId,
                "message-local-" + providerMessageId,
                "conversation-fictional-001",
                providerMessageId,
                "participant-fictional-001",
                "Mensagem fictícia para teste.",
                Instant.parse("2026-09-24T10:14:00Z"));
    }

    private static byte[] rawBody(String assetId, String providerMessageId) {
        return ("{\"asset\":\""
                        + assetId
                        + "\",\"message\":\""
                        + providerMessageId
                        + "\"}")
                .getBytes(StandardCharsets.UTF_8);
    }

    private static String officialTextPayload() {
        return officialPayload(textMessageJson("provider-message-fictional-301"));
    }

    private static String officialPayload(String messagesJson) {
        return officialEnvelope(officialEntry(messagesJson));
    }

    private static String officialEnvelope(String entriesJson) {
        return "{\"object\":\"whatsapp_business_account\",\"entry\":["
                + entriesJson
                + "]}";
    }

    private static String officialEntry(String messagesJson) {
        return "{\"id\":\"waba-fictional-001\",\"changes\":[{\"field\":\"messages\","
                + "\"value\":{\"messaging_product\":\"whatsapp\",\"metadata\":{"
                + "\"display_phone_number\":\"000000000\",\"phone_number_id\":\""
                + KNOWN_ASSET_ID
                + "\"},\"contacts\":[{\"profile\":{\"name\":\"Pessoa Fictícia\"},"
                + "\"wa_id\":\"participant-fictional-301\"}],\"messages\":["
                + messagesJson
                + "]}}]}";
    }

    private static String textMessageJson(String providerMessageId) {
        return "{\"from\":\"participant-fictional-301\",\"id\":\""
                + providerMessageId
                + "\",\"timestamp\":\"1790244840\",\"type\":\"text\","
                + "\"text\":{\"body\":\"Mensagem fictícia do webhook.\"}}";
    }

    private static ChannelConnection knownConnection() {
        return new ChannelConnection(
                "connection-fictional-001",
                "meta",
                MessagingChannel.WHATSAPP,
                Set.of(MessagingCapability.TEXT));
    }

    private static String sign(byte[] rawBody) {
        return sign(rawBody, APP_SECRET);
    }

    private static String sign(byte[] rawBody, byte[] secret) {
        try {
            Mac mac = Mac.getInstance("HmacSHA256");
            mac.init(new SecretKeySpec(secret, "HmacSHA256"));
            return "sha256=" + HexFormat.of().formatHex(mac.doFinal(rawBody));
        } catch (GeneralSecurityException exception) {
            throw new AssertionError("HmacSHA256 must be available to the test runtime", exception);
        }
    }

    private static final class Fixture {
        private final RecordingParser parser;
        private final RecordingAssetResolver resolver;
        private final RecordingMessageStore store = new RecordingMessageStore();
        private final MetaWebhookHandler handler;

        private Fixture(List<WebhookMember> members, Map<String, ChannelConnection> assets) {
            parser = new RecordingParser(members);
            resolver = new RecordingAssetResolver(assets);
            handler = new MetaWebhookHandler(
                    new MetaWebhookSignatureVerifier(APP_SECRET),
                    parser,
                    resolver,
                    store);
        }

        private static Fixture withKnownAsset() {
            return withKnownAsset(List.of(member(
                    "webhook-member-fictional-001", "provider-message-fictional-001")));
        }

        private static Fixture withKnownAsset(List<WebhookMember> members) {
            var connection = new ChannelConnection(
                    "connection-fictional-001",
                    "meta",
                    MessagingChannel.WHATSAPP,
                    Set.of(MessagingCapability.TEXT));
            return new Fixture(members, Map.of(KNOWN_ASSET_ID, connection));
        }

        private static Fixture withoutKnownAssets() {
            return new Fixture(
                    List.of(new WebhookMember(
                            UNKNOWN_ASSET_ID,
                            "webhook-member-fictional-002",
                            "message-local-provider-message-fictional-002",
                            "conversation-fictional-001",
                            "provider-message-fictional-002",
                            "participant-fictional-002",
                            "Mensagem fictícia para teste.",
                            Instant.parse("2026-09-24T10:14:00Z"))),
                    Map.of());
        }
    }

    private static final class RecordingParser implements WebhookPayloadParser {
        private final List<WebhookMember> members;
        private int calls;

        private RecordingParser(List<WebhookMember> members) {
            this.members = List.copyOf(members);
        }

        @Override
        public WebhookParseResult parse(byte[] rawBody) {
            calls++;
            return new WebhookParseResult(members, 0);
        }
    }

    private static final class RecordingAssetResolver implements ClinicAssetResolver {
        private final Map<String, ChannelConnection> assets;
        private int calls;

        private RecordingAssetResolver(Map<String, ChannelConnection> assets) {
            this.assets = Map.copyOf(assets);
        }

        @Override
        public Optional<ChannelConnection> resolve(String phoneAssetId) {
            calls++;
            return Optional.ofNullable(assets.get(phoneAssetId));
        }
    }

    private static final class RecordingMessageStore implements MessageStore {
        private final Map<String, Message> persistedMessages = new LinkedHashMap<>();
        private final Map<String, Integer> persistCounts = new LinkedHashMap<>();
        private final Set<String> failOnce = new java.util.HashSet<>();
        private int storeCalls;

        @Override
        public Optional<Message> findMessage(String messageId) {
            return Optional.ofNullable(persistedMessages.get(messageId));
        }

        @Override
        public Optional<Message> findByProviderReference(ProviderReference providerMessageReference) {
            return persistedMessages.values().stream()
                    .filter(message -> providerMessageReference.equals(message.providerMessageReference()))
                    .findFirst();
        }

        @Override
        public boolean storeInboundIfAbsent(ProviderEvent event, Message message) {
            storeCalls++;
            String providerMessageId = event.messageReference().externalId();
            if (failOnce.remove(providerMessageId)) {
                throw new RetryableWebhookException("fictional transient store failure");
            }
            boolean alreadyStored = persistedMessages.values().stream()
                    .anyMatch(existing -> existing.providerMessageReference()
                            .equals(event.messageReference()));
            if (alreadyStored) {
                return false;
            }
            persistedMessages.put(message.id(), message);
            persistCounts.merge(providerMessageId, 1, Integer::sum);
            return true;
        }

        private void failOnceForProviderMessage(String providerMessageId) {
            failOnce.add(providerMessageId);
        }

        private int persistCount(String providerMessageId) {
            return persistCounts.getOrDefault(providerMessageId, 0);
        }
    }
}
