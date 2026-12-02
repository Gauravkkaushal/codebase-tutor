package com.ex.shop.service;

import com.ex.shop.model.User;
import com.ex.shop.repo.UserRepository;
import java.util.Optional;
import org.springframework.stereotype.Service;

@Service
public class UserService {
    private final UserRepository repo;

    public UserService(UserRepository repo) {
        this.repo = repo;
    }

    public User register(String email) {
        String e = normalize(email);
        if (repo.existsByEmail(e)) {
            throw new IllegalStateException("user exists");
        }
        return repo.save(new User(e));
    }

    public Optional<User> find(Long id) {
        return repo.findById(id);
    }

    static String normalize(String email) {
        return email.trim().toLowerCase();
    }
}
