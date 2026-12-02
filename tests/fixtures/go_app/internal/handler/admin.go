package handler

import "github.com/gin-gonic/gin"

func RegisterAdmin(g *gin.RouterGroup) {
	g.GET("", stats)
	g.DELETE("/cache", flush)
}

func stats(c *gin.Context) {
	c.JSON(200, gin.H{"users": 0})
}

func flush(c *gin.Context) {
	c.Status(204)
}
