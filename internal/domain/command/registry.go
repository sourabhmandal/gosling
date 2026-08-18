package command

import (
	"errors"
	"fmt"
	"sort"
	"strings"
	"sync"
)

var (
	ErrCommandNotFound      = errors.New("command not found")
	ErrCommandAlreadyExists = errors.New("command already registered")
)

// Registry manages registered slash commands and autocomplete matching.
type Registry struct {
	mu       sync.RWMutex
	commands map[string]Command
}

// NewRegistry creates a new command registry.
func NewRegistry() *Registry {
	return &Registry{
		commands: make(map[string]Command),
	}
}

// Register adds a slash command to the registry.
func (r *Registry) Register(cmd Command) error {
	if cmd == nil {
		return errors.New("cannot register nil command")
	}

	r.mu.Lock()
	defer r.mu.Unlock()

	name := strings.TrimSpace(cmd.Name())
	if !strings.HasPrefix(name, "/") {
		name = "/" + name
	}

	if _, exists := r.commands[name]; exists {
		return fmt.Errorf("%w: %s", ErrCommandAlreadyExists, name)
	}

	r.commands[name] = cmd
	return nil
}

// MustRegister registers a command or panics.
func (r *Registry) MustRegister(cmd Command) {
	if err := r.Register(cmd); err != nil {
		panic(err)
	}
}

// Get finds a command by its exact name.
func (r *Registry) Get(name string) (Command, bool) {
	r.mu.RLock()
	defer r.mu.RUnlock()

	if !strings.HasPrefix(name, "/") {
		name = "/" + name
	}
	cmd, ok := r.commands[name]
	return cmd, ok
}

// List returns all registered commands.
func (r *Registry) List() []Command {
	r.mu.RLock()
	defer r.mu.RUnlock()

	list := make([]Command, 0, len(r.commands))
	for _, c := range r.commands {
		list = append(list, c)
	}
	sort.Slice(list, func(i, j int) bool {
		return list[i].Name() < list[j].Name()
	})
	return list
}

// AutocompleteCandidates returns all registered command names starting with the prefix.
func (r *Registry) AutocompleteCandidates(prefix string) []string {
	r.mu.RLock()
	defer r.mu.RUnlock()

	var matches []string
	for name := range r.commands {
		if strings.HasPrefix(name, prefix) {
			matches = append(matches, name)
		}
	}
	sort.Strings(matches)
	return matches
}
