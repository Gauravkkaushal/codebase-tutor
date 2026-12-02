package store

import "database/sql"

type User struct {
	ID    string
	Email string
}

type UserStore interface {
	Exists(email string) bool
	Insert(email string) (*User, error)
	Get(id string) (*User, error)
}

type PgStore struct {
	db *sql.DB
}

func NewPgStore(url string) *PgStore {
	db, _ := sql.Open("postgres", url)
	return &PgStore{db: db}
}

func (p *PgStore) Exists(email string) bool {
	var n int
	p.db.QueryRow("SELECT count(*) FROM users WHERE email=$1", email).Scan(&n)
	return n > 0
}

func (p *PgStore) Insert(email string) (*User, error) {
	u := &User{Email: email}
	err := p.db.QueryRow("INSERT INTO users(email) VALUES($1) RETURNING id", email).Scan(&u.ID)
	return u, err
}

func (p *PgStore) Get(id string) (*User, error) {
	u := &User{ID: id}
	err := p.db.QueryRow("SELECT email FROM users WHERE id=$1", id).Scan(&u.Email)
	return u, err
}
