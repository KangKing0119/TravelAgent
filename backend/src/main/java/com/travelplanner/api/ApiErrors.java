package com.travelplanner.api;

import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.http.converter.HttpMessageNotReadableException;
import org.springframework.web.bind.MethodArgumentNotValidException;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;
import org.springframework.web.server.ResponseStatusException;

@RestControllerAdvice
class ApiErrors {

    @ExceptionHandler(ResponseStatusException.class)
    ResponseEntity<ApiError> status(ResponseStatusException failure) {
        return ResponseEntity.status(failure.getStatusCode()).body(new ApiError(failure.getReason()));
    }

    @ExceptionHandler(MethodArgumentNotValidException.class)
    ResponseEntity<ApiError> validation(MethodArgumentNotValidException failure) {
        String message = failure.getBindingResult().getFieldErrors().stream()
                .findFirst()
                .map(field -> switch (field.getField()) {
                    case "destination" -> "请输入有效的目的地";
                    case "days" -> "行程天数须为 1 至 14 天";
                    case "travelers" -> "出行人数须为 1 至 16 人";
                    case "budget" -> "预算须为 0 至 100 万元的整数";
                    case "message" -> "请输入 1 至 1000 字的改程要求";
                    case "version", "baseVersion" -> "请选择有效的行程版本";
                    default -> "请检查输入内容";
                })
                .orElse("请检查输入内容");
        return ResponseEntity.badRequest().body(new ApiError(message));
    }

    @ExceptionHandler(HttpMessageNotReadableException.class)
    ResponseEntity<ApiError> unreadable() {
        return ResponseEntity.status(HttpStatus.BAD_REQUEST).body(new ApiError("请求格式有误，请检查日期和数字输入"));
    }

    record ApiError(String message) {}
}
