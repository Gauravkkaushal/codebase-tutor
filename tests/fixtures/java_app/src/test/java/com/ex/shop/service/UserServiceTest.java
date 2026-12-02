package com.ex.shop.service;

import static org.junit.jupiter.api.Assertions.assertEquals;
import org.junit.jupiter.api.Test;

class UserServiceTest {
    @Test
    void normalizes() {
        assertEquals("a@b.c", UserService.normalize(" A@B.c "));
    }
}
