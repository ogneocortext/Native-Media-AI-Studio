extends Node2D

# PlatformerPlaytest: builds a small 2D platformer room in code, walks an
# autoplay player through it one waypoint at a time, and reports whether
# the room is beatable and where the player got stuck.
#
# Run it by playing the main scene (PlaytestMain.tscn has this script on
# its root). Results print to the Output panel, then the run quits.
#
# Written for Godot 4.8 / GDScript 4: no string-built scripts, no @tool
# (an earlier draft rebuilt the room inside the editor and baked three
# generations of duplicate nodes into the saved scene), and the player
# is a real script file (AutoPlayer.gd) using the CharacterBody2D
# property model: velocity is the body's own property, move_and_slide()
# takes no arguments, and gravity is applied by hand via get_gravity().

const AutoPlayerScript := preload("res://AutoPlayer.gd")

const FLOOR_TOP := 400.0
const PLATFORM_TOPS := [280.0, 180.0, 80.0]
const PLATFORM_LEFTS := [100.0, 300.0, 500.0]
const PLATFORM_WIDTH := 120.0
const PLATFORM_THICK := 20.0
const PLAYER_RADIUS := 12.0
const PLAYER_START := Vector2(20.0, 380.0)
const PHASE_TIMEOUT := 6.0
const FELL_Y := 620.0

var player: CharacterBody2D
var platforms: Array[Rect2] = []
var goal := Vector2.ZERO
var waypoint_index := 0
var phase_time := 0.0
var elapsed := 0.0
var landed: Array[bool] = [false, false, false]
var reached_goal := false
var fell := false
var finished := false


func _ready() -> void:
	_build_room()
	_give_waypoint()
	print("Scene built: floor, 3 platforms, player, goal")
	print("=== PLAYTEST STARTED ===")


func _build_room() -> void:
	_add_static("Floor", Rect2(0.0, FLOOR_TOP, 800.0, 40.0), Color(0.45, 0.47, 0.52))
	for i in PLATFORM_TOPS.size():
		var rect := Rect2(PLATFORM_LEFTS[i], PLATFORM_TOPS[i], PLATFORM_WIDTH, PLATFORM_THICK)
		platforms.append(rect)
		_add_static("Platform%d" % (i + 1), rect, Color(0.35, 0.5, 0.75))

	# The goal is the standing point on the top platform.
	goal = Vector2(PLATFORM_LEFTS[2] + PLATFORM_WIDTH * 0.5, PLATFORM_TOPS[2] - PLAYER_RADIUS)
	var flag := Polygon2D.new()
	flag.name = "GoalFlag"
	flag.polygon = PackedVector2Array([
		Vector2(-3.0, 0.0), Vector2(3.0, 0.0), Vector2(3.0, -22.0),
		Vector2(17.0, -27.0), Vector2(3.0, -32.0)])
	flag.color = Color(0.3, 0.85, 0.4)
	flag.position = goal + Vector2(0.0, PLAYER_RADIUS)
	add_child(flag)

	player = CharacterBody2D.new()
	player.name = "Player"
	player.set_script(AutoPlayerScript)
	var body := Polygon2D.new()
	body.name = "Body"
	body.polygon = PackedVector2Array([
		Vector2(-10.0, -10.0), Vector2(10.0, -10.0),
		Vector2(10.0, 10.0), Vector2(-10.0, 10.0)])
	body.color = Color(0.62, 0.4, 0.95)
	player.add_child(body)
	var cs := CollisionShape2D.new()
	var circle := CircleShape2D.new()
	circle.radius = PLAYER_RADIUS
	cs.shape = circle
	player.add_child(cs)
	player.position = PLAYER_START
	add_child(player)


func _add_static(node_name: String, rect: Rect2, color: Color) -> void:
	var body := StaticBody2D.new()
	body.name = node_name
	body.position = rect.get_center()
	var cs := CollisionShape2D.new()
	var shape := RectangleShape2D.new()
	shape.size = rect.size
	cs.shape = shape
	body.add_child(cs)
	var poly := Polygon2D.new()
	var half := rect.size * 0.5
	poly.polygon = PackedVector2Array([
		Vector2(-half.x, -half.y), Vector2(half.x, -half.y),
		Vector2(half.x, half.y), Vector2(-half.x, half.y)])
	poly.color = color
	body.add_child(poly)
	add_child(body)


func _standing_point(index: int) -> Vector2:
	var rect := platforms[index]
	return Vector2(rect.get_center().x, rect.position.y - PLAYER_RADIUS)


# The waypoint is a landing point inset from the platform's near edge,
# not its center: aiming at the center makes the player reverse
# direction mid-jump and hop in place underneath the platform.
func _landing_point(index: int) -> Vector2:
	var rect := platforms[index]
	return Vector2(rect.position.x + 36.0, rect.position.y - PLAYER_RADIUS)


func _give_waypoint() -> void:
	if waypoint_index < platforms.size():
		player.set_target(_landing_point(waypoint_index), platforms[waypoint_index])
		print("Phase %d: heading for platform %d..." % [waypoint_index + 1, waypoint_index + 1])
	else:
		player.set_target(goal, platforms[platforms.size() - 1])
		print("Phase %d: heading for the goal..." % (platforms.size() + 1))


func _physics_process(delta: float) -> void:
	if finished or player == null:
		return
	elapsed += delta
	phase_time += delta

	if player.is_on_floor():
		for i in platforms.size():
			if landed[i]:
				continue
			var rect := platforms[i]
			if absf(player.global_position.y - _standing_point(i).y) < 6.0 \
					and player.global_position.x >= rect.position.x - 4.0 \
					and player.global_position.x <= rect.end.x + 4.0:
				landed[i] = true
				print("Landed on platform %d at t=%.1fs, pos=%s" % [i + 1, elapsed, str(player.global_position)])

	if not reached_goal and player.is_on_floor() and player.global_position.distance_to(goal) < 26.0:
		reached_goal = true
		_finish()
		return

	if player.global_position.y > FELL_Y:
		fell = true
		_finish()
		return

	if waypoint_index < platforms.size() and landed[waypoint_index]:
		waypoint_index += 1
		phase_time = 0.0
		_give_waypoint()

	if phase_time > PHASE_TIMEOUT:
		_finish()


func _finish() -> void:
	finished = true
	player.clear_target()
	print("")
	print("========== PLAYTEST RESULTS ==========")
	print("Platform 1 reached: %s" % str(landed[0]))
	print("Platform 2 reached: %s" % str(landed[1]))
	print("Platform 3 reached: %s" % str(landed[2]))
	print("Goal reached: %s" % str(reached_goal))
	print("Player fell: %s" % str(fell))
	print("Total time: %.1fs" % elapsed)
	print("Final position: %s" % str(player.global_position))
	print("ISSUES FOUND:")
	var issues := 0
	for i in platforms.size():
		if not landed[i]:
			print("  - Never landed on platform %d" % (i + 1))
			issues += 1
	if not reached_goal and not fell:
		if waypoint_index < platforms.size():
			print("  - Timed out heading for platform %d (stuck point)" % (waypoint_index + 1))
		else:
			print("  - Timed out heading for the goal (stuck point)")
		issues += 1
	if fell:
		print("  - Player fell out of the room")
		issues += 1
	if issues == 0:
		print("  - None. The room is beatable.")
	print("======================================")
	get_tree().create_timer(1.5).timeout.connect(func() -> void: get_tree().quit())
