package main

import (
	"log"
	"os"

	"github.com/gin-gonic/gin"

	"example.com/shop/internal/handler"
	"example.com/shop/internal/service"
	"example.com/shop/internal/store"
)

func main() {
	db := store.NewPgStore(os.Getenv("DATABASE_URL"))
	svc := service.NewUserService(db)
	h := handler.NewUserHandler(svc)

	r := gin.Default()
	api := r.Group("/api")
	api.POST("/users", h.Create)
	api.GET("/users/:id", h.Get)
	r.GET("/health", health)
	handler.RegisterAdmin(api.Group("/admin"))
	log.Fatal(r.Run(":" + os.Getenv("PORT")))
}

func health(c *gin.Context) {
	c.JSON(200, gin.H{"ok": true})
}
