package com.ex.shop.web;

import com.ex.shop.model.User;
import com.ex.shop.service.UserService;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/api/users")
public class UserController {
    private final UserService userService;

    public UserController(UserService userService) {
        this.userService = userService;
    }

    @PostMapping
    public ResponseEntity<User> create(@RequestBody User body) {
        if (body.getEmail() == null) {
            return ResponseEntity.badRequest().build();
        }
        User saved = userService.register(body.getEmail());
        return ResponseEntity.ok(saved);
    }

    @GetMapping("/{id}")
    public ResponseEntity<User> get(@PathVariable Long id) {
        return userService.find(id).map(ResponseEntity::ok).orElse(ResponseEntity.notFound().build());
    }
}
