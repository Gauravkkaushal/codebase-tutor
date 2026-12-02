package service

import "testing"

func TestNormalize(t *testing.T) {
	if normalize(" A@B.c ") != "a@b.c" {
		t.Fatal("normalize")
	}
}
