package pt.elpesclinic.messaging.webhook;

import com.fasterxml.jackson.core.StreamReadFeature;
import com.fasterxml.jackson.databind.DeserializationFeature;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.node.ArrayNode;
import com.fasterxml.jackson.databind.node.ObjectNode;
import com.fasterxml.jackson.databind.json.JsonMapper;
import java.nio.charset.StandardCharsets;
import java.io.IOException;
import java.security.MessageDigest;
import java.time.DateTimeException;
import java.time.Instant;
import java.util.ArrayList;
import java.util.HexFormat;
import java.util.List;
import java.util.Set;

public final class StrictMetaWebhookPayloadParser implements WebhookPayloadParser {
    private static final int MAX_COLLECTION_ITEMS = 1_000;
    private static final int MAX_ID_LENGTH = 512;
    private static final int MAX_TEXT_LENGTH = 8_192;
    private static final JsonMapper JSON = JsonMapper.builder()
            .enable(StreamReadFeature.STRICT_DUPLICATE_DETECTION)
            .enable(DeserializationFeature.FAIL_ON_TRAILING_TOKENS)
            .build();

    private final int maxBodyBytes;

    public StrictMetaWebhookPayloadParser(int maxBodyBytes) {
        if (maxBodyBytes < 1) {
            throw new IllegalArgumentException("maxBodyBytes must be positive");
        }
        this.maxBodyBytes = maxBodyBytes;
    }

    @Override
    public WebhookParseResult parse(byte[] rawBody) {
        if (rawBody == null || rawBody.length == 0 || rawBody.length > maxBodyBytes) {
            throw invalid();
        }

        final JsonNode parsed;
        try {
            parsed = JSON.readTree(rawBody);
        } catch (IOException error) {
            throw invalid();
        }
        var root = object(parsed, Set.of("object", "entry"), Set.of());
        if (!text(root, "object", MAX_ID_LENGTH).equals("whatsapp_business_account")) {
            throw invalid();
        }

        var members = new ArrayList<WebhookMember>();
        var rejectedMembers = 0;
        for (var entryNode : array(root, "entry")) {
            try {
                var entry = object(entryNode, Set.of("id", "changes"), Set.of("time"));
                text(entry, "id", MAX_ID_LENGTH);
                if (entry.has("time") && !entry.get("time").canConvertToLong()) {
                    throw invalid();
                }
                for (var changeNode : array(entry, "changes")) {
                    var change = object(changeNode, Set.of("field", "value"), Set.of());
                    if (!text(change, "field", MAX_ID_LENGTH).equals("messages")) {
                        throw invalid();
                    }
                    var changeResult = parseValue(change.get("value"));
                    members.addAll(changeResult.members());
                    rejectedMembers += changeResult.rejectedMembers();
                    if (members.size() > MAX_COLLECTION_ITEMS) {
                        throw invalid();
                    }
                }
            } catch (InvalidWebhookPayloadException error) {
                rejectedMembers++;
            }
        }
        if (members.isEmpty() && rejectedMembers == 0) {
            throw invalid();
        }
        return new WebhookParseResult(members, rejectedMembers);
    }

    private static WebhookParseResult parseValue(JsonNode valueNode) {
        var value = object(
                valueNode,
                Set.of("messaging_product", "metadata", "messages"),
                Set.of("contacts"));
        if (!text(value, "messaging_product", MAX_ID_LENGTH).equals("whatsapp")) {
            throw invalid();
        }

        var metadata = object(
                value.get("metadata"),
                Set.of("phone_number_id"),
                Set.of("display_phone_number"));
        var assetId = text(metadata, "phone_number_id", MAX_ID_LENGTH);
        if (metadata.has("display_phone_number")) {
            text(metadata, "display_phone_number", MAX_ID_LENGTH);
        }
        if (value.has("contacts")) {
            validateContacts(value.get("contacts"));
        }

        var members = new ArrayList<WebhookMember>();
        var rejectedMembers = 0;
        for (var messageNode : array(value, "messages")) {
            try {
                var message = object(
                        messageNode,
                        Set.of("from", "id", "timestamp", "type"),
                        Set.of("text", "context", "identity", "referral", "errors"));
                var participantId = text(message, "from", MAX_ID_LENGTH);
                var providerMessageId = text(message, "id", MAX_ID_LENGTH);
                if (!text(message, "type", MAX_ID_LENGTH).equals("text")) {
                    throw invalid();
                }
                validateIgnoredOptionalFields(message);
                var text = object(message.get("text"), Set.of("body"), Set.of());
                var content = text(text, "body", MAX_TEXT_LENGTH);
                var occurredAt = timestamp(text(message, "timestamp", 32));
                members.add(new WebhookMember(
                        assetId,
                        providerMessageId,
                        stableId("message", assetId, providerMessageId),
                        stableId("conversation", assetId, participantId),
                        providerMessageId,
                        participantId,
                        content,
                        occurredAt));
            } catch (InvalidWebhookPayloadException error) {
                rejectedMembers++;
            }
        }
        return new WebhookParseResult(members, rejectedMembers);
    }

    private static void validateIgnoredOptionalFields(ObjectNode message) {
        if (message.has("context")) {
            validateContext(message.get("context"));
        }
        if (message.has("identity")) {
            validateIdentity(message.get("identity"));
        }
        if (message.has("referral")) {
            validateReferral(message.get("referral"));
        }
        if (message.has("errors")) {
            validateErrors(message.get("errors"));
        }
    }

    private static void validateContext(JsonNode contextNode) {
        var context = object(
                contextNode,
                Set.of(),
                Set.of("forwarded", "frequently_forwarded", "from", "id", "referred_product"));
        requireNonEmpty(context);
        optionalBoolean(context, "forwarded");
        optionalBoolean(context, "frequently_forwarded");
        optionalText(context, "from", MAX_ID_LENGTH);
        optionalText(context, "id", MAX_ID_LENGTH);
        if (context.has("referred_product")) {
            var product = object(
                    context.get("referred_product"),
                    Set.of("catalog_id", "product_retailer_id"),
                    Set.of());
            text(product, "catalog_id", MAX_ID_LENGTH);
            text(product, "product_retailer_id", MAX_ID_LENGTH);
        }
    }

    private static void validateIdentity(JsonNode identityNode) {
        var identity = object(
                identityNode,
                Set.of("acknowledged", "created_timestamp", "hash"),
                Set.of());
        booleanValue(identity, "acknowledged");
        text(identity, "created_timestamp", MAX_ID_LENGTH);
        text(identity, "hash", MAX_ID_LENGTH);
    }

    private static void validateReferral(JsonNode referralNode) {
        var referral = object(
                referralNode,
                Set.of(),
                Set.of(
                        "source_url",
                        "source_type",
                        "source_id",
                        "headline",
                        "body",
                        "media_type",
                        "image_url",
                        "video_url",
                        "thumbnail_url",
                        "ctwa_clid",
                        "welcome_message"));
        requireNonEmpty(referral);
        for (var field : List.of(
                "source_url",
                "source_type",
                "source_id",
                "headline",
                "body",
                "media_type",
                "image_url",
                "video_url",
                "thumbnail_url",
                "ctwa_clid",
                "welcome_message")) {
            optionalText(referral, field, MAX_TEXT_LENGTH);
        }
    }

    private static void validateErrors(JsonNode errorsNode) {
        for (var errorNode : array(errorsNode)) {
            var error = object(
                    errorNode,
                    Set.of("code", "title"),
                    Set.of("message", "details", "href", "error_data"));
            if (!error.get("code").canConvertToInt()) {
                throw invalid();
            }
            text(error, "title", MAX_TEXT_LENGTH);
            optionalText(error, "message", MAX_TEXT_LENGTH);
            optionalText(error, "details", MAX_TEXT_LENGTH);
            optionalText(error, "href", MAX_TEXT_LENGTH);
            if (error.has("error_data")) {
                var errorData = object(
                        error.get("error_data"), Set.of(), Set.of("details", "messaging_product"));
                requireNonEmpty(errorData);
                optionalText(errorData, "details", MAX_TEXT_LENGTH);
                optionalText(errorData, "messaging_product", MAX_ID_LENGTH);
            }
        }
    }

    private static void requireNonEmpty(ObjectNode object) {
        if (object.isEmpty()) {
            throw invalid();
        }
    }

    private static void optionalText(ObjectNode object, String field, int maxLength) {
        if (object.has(field)) {
            text(object, field, maxLength);
        }
    }

    private static void optionalBoolean(ObjectNode object, String field) {
        if (object.has(field)) {
            booleanValue(object, field);
        }
    }

    private static boolean booleanValue(ObjectNode object, String field) {
        var node = object.get(field);
        if (node == null || !node.isBoolean()) {
            throw invalid();
        }
        return node.booleanValue();
    }

    private static void validateContacts(JsonNode contactsNode) {
        for (var contactNode : array(contactsNode)) {
            var contact = object(contactNode, Set.of("profile", "wa_id"), Set.of());
            text(contact, "wa_id", MAX_ID_LENGTH);
            var profile = object(contact.get("profile"), Set.of("name"), Set.of());
            text(profile, "name", MAX_TEXT_LENGTH);
        }
    }

    private static ObjectNode object(
            JsonNode node, Set<String> required, Set<String> optional) {
        if (!(node instanceof ObjectNode object)) {
            throw invalid();
        }
        var fields = object.propertyStream()
                .map(java.util.Map.Entry::getKey)
                .collect(java.util.stream.Collectors.toSet());
        var allowed = new java.util.HashSet<>(required);
        allowed.addAll(optional);
        if (!fields.containsAll(required) || !allowed.containsAll(fields)) {
            throw invalid();
        }
        return object;
    }

    private static ArrayNode array(ObjectNode object, String field) {
        return array(object.get(field));
    }

    private static ArrayNode array(JsonNode node) {
        if (!(node instanceof ArrayNode array)
                || array.isEmpty()
                || array.size() > MAX_COLLECTION_ITEMS) {
            throw invalid();
        }
        return array;
    }

    private static String text(ObjectNode object, String field, int maxLength) {
        var node = object.get(field);
        if (node == null || !node.isTextual()) {
            throw invalid();
        }
        var value = node.textValue();
        if (value.isBlank()
                || value.length() > maxLength
                || value.indexOf('\u0000') >= 0) {
            throw invalid();
        }
        return value;
    }

    private static Instant timestamp(String value) {
        try {
            if (!value.chars().allMatch(Character::isDigit)) {
                throw invalid();
            }
            return Instant.ofEpochSecond(Long.parseLong(value));
        } catch (NumberFormatException | DateTimeException error) {
            throw invalid();
        }
    }

    private static String stableId(String prefix, String first, String second) {
        try {
            var digest = MessageDigest.getInstance("SHA-256");
            digest.update(first.getBytes(StandardCharsets.UTF_8));
            digest.update((byte) 0);
            digest.update(second.getBytes(StandardCharsets.UTF_8));
            return prefix + "-" + HexFormat.of().formatHex(digest.digest());
        } catch (java.security.NoSuchAlgorithmException error) {
            throw new IllegalStateException("SHA-256 is unavailable", error);
        }
    }

    private static InvalidWebhookPayloadException invalid() {
        return new InvalidWebhookPayloadException();
    }
}
