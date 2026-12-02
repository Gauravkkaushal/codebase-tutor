package service

import (
	"errors"
	"strings"

	"example.com/shop/internal/store"
)

var ErrExists = errors.New("user exists")

type UserService struct {
	repo store.UserStore
}

func NewUserService(repo store.UserStore) *UserService {
	return &UserService{repo: repo}
}

func (s *UserService) Register(email string) (*store.User, error) {
	email = normalize(email)
	if s.repo.Exists(email) {
		return nil, ErrExists
	}
	return s.repo.Insert(email)
}

func (s *UserService) Find(id string) (*store.User, error) {
	return s.repo.Get(id)
}

func normalize(e string) string {
	return strings.ToLower(strings.TrimSpace(e))
}
