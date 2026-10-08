package pt.elpesclinic.messaging.webhook;

import java.security.GeneralSecurityException;
import java.security.MessageDigest;
import java.util.HexFormat;
import java.util.List;
import java.util.Objects;
import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;

public final class MetaWebhookSignatureVerifier {
    private static final String PREFIX = "sha256=";
    private static final int SHA256_HEX_LENGTH = 64;

    private final List<byte[]> appSecrets;

    public MetaWebhookSignatureVerifier(byte[] appSecret) {
        this(List.of(appSecret));
    }

    public MetaWebhookSignatureVerifier(List<byte[]> appSecrets) {
        Objects.requireNonNull(appSecrets, "appSecrets must not be null");
        if (appSecrets.isEmpty()) {
            throw new IllegalArgumentException("At least one app secret is required");
        }
        this.appSecrets = appSecrets.stream().map(secret -> {
            var checked = Objects.requireNonNull(secret, "app secret must not be null");
            if (checked.length == 0) {
                throw new IllegalArgumentException("app secret must not be empty");
            }
            return checked.clone();
        }).toList();
    }

    public boolean isValid(byte[] rawBody, String signatureHeader) {
        if (rawBody == null
                || signatureHeader == null
                || !signatureHeader.startsWith(PREFIX)
                || signatureHeader.length() != PREFIX.length() + SHA256_HEX_LENGTH) {
            return false;
        }

        final byte[] supplied;
        try {
            supplied = HexFormat.of().parseHex(signatureHeader.substring(PREFIX.length()));
        } catch (IllegalArgumentException error) {
            return false;
        }

        var matched = false;
        for (var secret : appSecrets) {
            matched |= MessageDigest.isEqual(supplied, hmac(secret, rawBody));
        }
        return matched;
    }

    private static byte[] hmac(byte[] secret, byte[] rawBody) {
        try {
            var mac = Mac.getInstance("HmacSHA256");
            mac.init(new SecretKeySpec(secret, "HmacSHA256"));
            return mac.doFinal(rawBody);
        } catch (GeneralSecurityException error) {
            throw new IllegalStateException("HmacSHA256 is unavailable", error);
        }
    }
}
