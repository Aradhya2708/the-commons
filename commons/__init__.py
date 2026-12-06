"""The Commons: an API-first artificial society laboratory.

Layers, each using only those above it in this list:

    rules, chance, events, config    vocabulary: outcomes, randomness, records, constants
    state, goods                     lookups on the world dict; bundles and containers
    world/                           the environment: terrain, ecology, wildlife, climate, piles
    body/                            an agent's body: age, appearance, condition, skills,
                                     carrying, tools, needs, lifecycle
    senses/                          perception and what each reader may observe
    actions/                         one module per kind of activity, plus the scheduler
    genesis, tick                    making a world; the order of physics each tick
    app/                             persistence, credentials, HTTP, the real-time clock

The engine supplies physics only. Goals, language, memory, norms and
relationships belong to the external controllers (the players' agents).
"""
