package com.ex.shop.model;

public class User {
    private Long id;
    private String email;

    public User(String email) {
        this.email = email;
    }

    public String getEmail() {
        return email;
    }
}
