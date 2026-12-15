# PlatformerPlaytest.gd
# Attach this script to a Node2D in your scene, then press F6 to run.
# It builds a 2D platformer room, auto-playtests it, and reports results.
#
# Setup:
# 1. Create a new 2D scene in Godot
# 2. Add a Node2D as the root
# 3. Attach this script to the root node
# 4. Press F6 (Play Scene) to run the playtest
#
# The script will:
#   - Create a floor, three rising platforms, a player, and a goal
#   - Auto-play: move right, jump to reach each platform
#   - Print results to the Output panel
#   - Leave the scene running so you can inspect it

@tool
extends Node2D

# ---- Tunables ----
const FLOOR_Y := 400.0
const PLATFORM_HEIGHTS := [280.0, 180.0, 80.0]  # Three platforms, rising
const PLATFORM_X_OFFSETS := [100.0, 300.0, 500.0]
const PLAYER_START := Vector2(50.0, 350.0)
const PLAYER_SPEED := 200.0
const PLAYER_JUMP := -350.0
const GOAL_X := 550.0
const GOAL_Y := 30.0

# ---- References ----
@onready var player: CharacterBody2D
@onready var floor: StaticBody2D
@onready var platforms: Array[StaticBody2D]
@onready var goal: Marker2D

# ---- Playtest state ----
var playtest_phase := 0  # 0=setup, 1=moving_to_platform_1, 2=moving_to_platform_2, 3=moving_to_goal, 4=done
var playtest_timer := 0.0
var results: Array[String] = []
var player_on_platform_1 := false
var player_on_platform_2 := false
var player_on_platform_3 := false
var player_reached_goal := false
var player_fell := false

func _ready() -> void:
	build_scene()
	# Give physics a frame to settle, then start playtest
	await get_tree().create_timer(0.5).timeout
	start_playtest()

func build_scene() -> void:
	# Clear any existing children (except this node)
	for child in get_children():
		if child != self:
			child.queue_free()

	# ---- Floor ----
	floor = StaticBody2D.new()
	floor.name = "Floor"
	var floor_cs = CollisionShape2D.new()
	floor_cs.shape = RectangleShape2D.new()
	floor_cs.shape.size = Vector2(800.0, 40.0)
	floor_cs.position = Vector2(400.0, FLOOR_Y + 20.0)
	floor.add_child(floor_cs)
	floor.position = Vector2(0.0, FLOOR_Y)
	add_child(floor)

	# ---- Platforms ----
	platforms = []
	for i in range(3):
		p = StaticBody2D.new()
		p.name = "Platform_$(i + 1)"
		var cs = CollisionShape2D.new()
		cs.shape = RectangleShape2D.new()
		cs.shape.size = Vector2(120.0, 20.0)
		cs.position = Vector2(60.0, 10.0)
		p.add_child(cs)
		p.position = Vector2(PLATFORM_X_OFFSETS[i], PLATFORM_HEIGHTS[i])
		add_child(p)
		platforms.append(p)

	# ---- Player ----
	player = CharacterBody2D.new()
	player.name = "Player"
	var sprite = Sprite2D.new()
	sprite.name = "Sprite"
	sprite.texture = load("res://icon.png") if FileAccess.file_exists("res://icon.png") else null
	sprite.scale = Vector2(0.5, 0.5)
	player.add_child(sprite)
	var cs = CollisionShape2D.new()
	cs.shape = CircleShape2D.new()
	cs.shape.radius = 12.0
	cs.position = Vector2(0.0, 0.0)
	player.add_child(cs)
	player.position = PLAYER_START
	add_child(player)

	# Player movement script
	var player_script = GDScript.new()
	player_script.source = """
extends CharacterBody2D

const SPEED := 200.0
const JUMP := -350.0
var move_dir := 0.0
var auto_jump_timer := 0.0
var auto_move_timer := 0.0
var playtest_phase := 0

func _physics_process(delta: float) -> void:
	var velocity := velocity
	
	# Auto-play movement
	if auto_move_timer > 0:
		auto_move_timer -= delta
		if auto_move_timer <= 0:
			auto_move_timer = 0
			move_dir = 0.0
	
	if playtest_phase == 0:
		# Waiting to start
		velocity.x = 0
	elif playtest_phase == 1:
		# Move right to platform 1
		move_dir = 1.0
		auto_move_timer = 2.0
	elif playtest_phase == 2:
		# Jump to platform 1, then move to platform 2
		if is_on_floor():
			velocity.y = JUMP
		move_dir = 1.0
	elif playtest_phase == 3:
		# Jump to platform 2, then to goal
		if is_on_floor():
			velocity.y = JUMP
		move_dir = 1.0
	elif playtest_phase == 4:
		# Move to goal
		move_dir = 1.0
	elif playtest_phase == 5:
		# Done - stand still
		move_dir = 0.0
	
	velocity.x = move_dir * SPEED
	velocity = move_and_slide()
	
	# Store phase for external reading
	"""

	player.set_script(player_script)

	# ---- Goal ----
	goal = Marker2D.new()
	goal.name = "Goal"
	goal.position = Vector2(GOAL_X, GOAL_Y)
	add_child(goal)

	print("Scene built: floor, 3 platforms, player, goal")

func start_playtest() -> void:
	playtest_phase = 1
	playtest_timer = 0.0
	print("=== PLAYTEST STARTED ===")
	print("Phase 1: Moving to platform 1...")

func _physics_process(delta: float) -> void:
	playtest_timer += delta

	# Update player's phase from our playtest state
	if player.has_method("set_playtest_phase"):
		player.set_playtest_phase(playtest_phase)

	# Check player state
	if player.is_on_floor():
		# Check which platform
		for i, p in enumerate(platforms):
			if abs(player.global_position.y - p.global_position.y) < 30.0:
				if i == 0 and not player_on_platform_1:
					player_on_platform_1 = true
					print(f"Landed on platform 1 at t={playtest_timer:.1f}s, pos={player.global_position}")
				if i == 1 and not player_on_platform_2:
					player_on_platform_2 = true
					print(f"Landed on platform 2 at t={playtest_timer:.1f}s, pos={player.global_position}")
				if i == 2:
					print(f"Landed on platform 3 at t={playtest_timer:.1f}s, pos={player.global_position}")

		# Check goal
		if abs(player.global_position.x - GOAL_X) < 40.0 and abs(player.global_position.y - GOAL_Y) < 40.0:
			if not player_reached_goal:
				player_reached_goal = true
				print(f"*** REACHED GOAL at t={playtest_timer:.1f}s! ***")
				playtest_phase = 5
				print("=== PLAYTEST COMPLETE ===")
				print_results()

	# Check if player fell
	if player.global_position.y > FLOOR_Y + 100.0:
		if not player_fell:
			player_fell = true
			print(f"*** PLAYER FELL at t={playtest_timer:.1f}s, pos={player.global_position} ***")
			print("=== PLAYTEST FAILED ===")
			print_results()

	# Phase transitions based on timer
	if playtest_phase == 1 and playtest_timer > 2.5:
		# Should be on platform 1 by now, jump to platform 2
		playtest_phase = 2
		print("Phase 2: Jumping to platform 2...")
	elif playtest_phase == 2 and playtest_timer > 5.0:
		# Should be on platform 2 by now, jump to platform 3
		playtest_phase = 3
		print("Phase 3: Jumping to platform 3...")
	elif playtest_phase == 3 and playtest_timer > 7.5:
		# Should be on platform 3 by now, move to goal
		playtest_phase = 4
		print("Phase 4: Moving to goal...")

func print_results() -> void:
	print("")
	print("========== PLAYTEST RESULTS ==========")
	print(f"Platform 1 reached: {player_on_platform_1}")
	print(f"Platform 2 reached: {player_on_platform_2}")
	print(f"Platform 3 reached: {player_on_platform_3 if 'player_on_platform_3' in globals() else 'N/A'}")
	print(f"Goal reached: {player_reached_goal}")
	print(f"Player fell: {player_fell}")
	print(f"Total time: {playtest_timer:.1f}s")
	print(f"Final position: {player.global_position}")
	print("========================================")
	print("")
	print("ISSUES FOUND:")
	if not player_on_platform_1:
		print("  - Cannot reach platform 1 (jump too short or platform too far)")
	if not player_on_platform_2:
		print("  - Cannot reach platform 2")
	if player_fell:
		print("  - Player fell off the level")
	if player_on_platform_1 and player_on_platform_2 and player_reached_goal and not player_fell:
		print("  - None! Platformer is beatable.")
	print("========================================")
