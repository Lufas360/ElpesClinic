package pt.elpesclinic.messaging.api;

public record ApiResponse(int statusCode, String contentType, Object body) {
    public static ApiResponse json(int statusCode, Object body) {
        return new ApiResponse(statusCode, "application/json", body);
    }
}
