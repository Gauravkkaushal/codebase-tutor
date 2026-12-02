package com.ex.shop.repo;

import com.ex.shop.model.User;
import java.util.Optional;

public interface UserRepository {
    boolean existsByEmail(String email);
    User save(User u);
    Optional<User> findById(Long id);
}
