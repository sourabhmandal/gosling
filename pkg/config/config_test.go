package config_test

import (
	"os"
	"testing"

	"github.com/sambhavlabs/gosling/pkg/config"
)

func TestLoadFromEnv(t *testing.T) {
	_ = os.Setenv("GOSLING_BASE_URL", "http://custom-host:8080/v1")
	_ = os.Setenv("GOSLING_MODEL", "custom-qwen")
	_ = os.Setenv("GOSLING_TEMPERATURE", "0.2")
	_ = os.Setenv("GOSLING_MAX_ITERATIONS", "15")

	defer func() {
		_ = os.Unsetenv("GOSLING_BASE_URL")
		_ = os.Unsetenv("GOSLING_MODEL")
		_ = os.Unsetenv("GOSLING_TEMPERATURE")
		_ = os.Unsetenv("GOSLING_MAX_ITERATIONS")
	}()

	cfg := config.LoadFromEnv()

	if cfg.BaseURL != "http://custom-host:8080/v1" {
		t.Errorf("expected BaseURL 'http://custom-host:8080/v1', got %s", cfg.BaseURL)
	}
	if cfg.Model != "custom-qwen" {
		t.Errorf("expected Model 'custom-qwen', got %s", cfg.Model)
	}
	if cfg.Temperature != 0.2 {
		t.Errorf("expected Temperature 0.2, got %f", cfg.Temperature)
	}
	if cfg.MaxIterations != 15 {
		t.Errorf("expected MaxIterations 15, got %d", cfg.MaxIterations)
	}
}
