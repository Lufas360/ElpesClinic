package pt.elpesclinic.messaging.api;

import java.util.Objects;

public record ApiRequest(String method, String path, String contentType, String body) {
    public ApiRequest {
        method = Objects.requireNonNull(method, "method must not be null");
        path = Objects.requireNonNull(path, "path must not be null");
    }

    public static ApiRequest get(String path) {
        return new ApiRequest("GET", path, null, null);
    }

    public static ApiRequest post(String path, String contentType, String body) {
        return new ApiRequest("POST", path, contentType, body);
    }
}
