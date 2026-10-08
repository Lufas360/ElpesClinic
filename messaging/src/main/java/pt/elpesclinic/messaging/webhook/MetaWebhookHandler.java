package pt.elpesclinic.messaging.webhook;

import java.time.Instant;
import java.util.ArrayList;
import java.util.List;
import java.util.Objects;
import pt.elpesclinic.messaging.domain.ChannelConnection;
import pt.elpesclinic.messaging.domain.Message;
import pt.elpesclinic.messaging.domain.MessageNormalizer;
import pt.elpesclinic.messaging.domain.MessagingChannel;
import pt.elpesclinic.messaging.domain.ProviderEvent;
import pt.elpesclinic.messaging.domain.ProviderNamespace;
import pt.elpesclinic.messaging.domain.ProviderReference;
import pt.elpesclinic.messaging.port.MessageStore;

public final class MetaWebhookHandler {
    private final MetaWebhookSignatureVerifier signatureVerifier;
    private final WebhookPayloadParser parser;
    private final ClinicAssetResolver assetResolver;
    private final MessageStore messageStore;

    public MetaWebhookHandler(
            MetaWebhookSignatureVerifier signatureVerifier,
            WebhookPayloadParser parser,
            ClinicAssetResolver assetResolver,
            MessageStore messageStore) {
        this.signatureVerifier =
                Objects.requireNonNull(signatureVerifier, "signatureVerifier must not be null");
        this.parser = Objects.requireNonNull(parser, "parser must not be null");
        this.assetResolver =
                Objects.requireNonNull(assetResolver, "assetResolver must not be null");
        this.messageStore = Objects.requireNonNull(messageStore, "messageStore must not be null");
    }

    public WebhookHandlingResult handle(
            byte[] rawBody, String signatureHeader, Instant serverReceivedAt) {
        var receivedAt =
                Objects.requireNonNull(serverReceivedAt, "serverReceivedAt must not be null");
        if (!signatureVerifier.isValid(rawBody, signatureHeader)) {
            return result(WebhookHandlingResult.Status.REJECTED, "INVALID_PROVIDER_SIGNATURE");
        }

        final WebhookParseResult parsed;
        try {
            parsed = Objects.requireNonNull(
                    parser.parse(rawBody.clone()), "parser result must not be null");
        } catch (RuntimeException error) {
            return result(WebhookHandlingResult.Status.REJECTED, "INVALID_PROVIDER_PAYLOAD");
        }
        if (parsed.members().isEmpty()) {
            return result(WebhookHandlingResult.Status.ACCEPTED, "EVENT_IGNORED_UNSUPPORTED");
        }

        var routed = new ArrayList<RoutedMember>(parsed.members().size());
        var unknownAssets = 0;
        var rejectedMembers = parsed.rejectedMembers();
        var retryRequired = false;
        for (var member : parsed.members()) {
            final java.util.Optional<ChannelConnection> connection;
            try {
                connection = assetResolver.resolve(member.assetId());
            } catch (RuntimeException error) {
                retryRequired = true;
                continue;
            }
            if (connection.isEmpty() || !isWhatsAppMetaConnection(connection.orElseThrow())) {
                unknownAssets++;
                continue;
            }
            try {
                routed.add(normalize(member, connection.orElseThrow(), receivedAt));
            } catch (RuntimeException error) {
                rejectedMembers++;
            }
        }

        for (var item : routed) {
            try {
                messageStore.storeInboundIfAbsent(item.event(), item.message());
            } catch (RuntimeException error) {
                retryRequired = true;
            }
        }
        if (retryRequired) {
            return result(
                    WebhookHandlingResult.Status.RETRYABLE_FAILURE,
                    "WEBHOOK_RETRY_REQUIRED");
        }
        if (routed.isEmpty() && unknownAssets > 0) {
            return result(
                    WebhookHandlingResult.Status.IGNORED_UNKNOWN_ASSET,
                    "UNKNOWN_PROVIDER_ASSET");
        }
        if (routed.isEmpty()) {
            return result(WebhookHandlingResult.Status.REJECTED, "INVALID_PROVIDER_PAYLOAD");
        }
        if (unknownAssets > 0 || rejectedMembers > 0) {
            return result(
                    WebhookHandlingResult.Status.ACCEPTED,
                    "EVENT_RECEIVED_WITH_REJECTIONS");
        }
        return result(WebhookHandlingResult.Status.ACCEPTED, "EVENT_RECEIVED");
    }

    private static boolean isWhatsAppMetaConnection(ChannelConnection connection) {
        return connection.channel() == MessagingChannel.WHATSAPP
                && connection.provider().equalsIgnoreCase("meta");
    }

    private static RoutedMember normalize(
            WebhookMember member, ChannelConnection connection, Instant serverReceivedAt) {
        var namespace = new ProviderNamespace(
                connection.provider(), connection.channel(), connection.id());
        var event = ProviderEvent.inboundText(
                ProviderReference.event(namespace, member.memberId()),
                ProviderReference.message(namespace, member.providerMessageId()),
                ProviderReference.participant(namespace, member.participantId()),
                member.content(),
                member.providerOccurredAt(),
                serverReceivedAt);
        var message = MessageNormalizer.normalizeInboundText(
                member.messageId(), member.conversationId(), event);
        return new RoutedMember(event, message);
    }

    private static WebhookHandlingResult result(
            WebhookHandlingResult.Status status, String code) {
        return new WebhookHandlingResult(status, code);
    }

    private record RoutedMember(ProviderEvent event, Message message) {}
}
