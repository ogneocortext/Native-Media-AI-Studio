extends CharacterBody2D

# AutoPlayer: the autoplay character for the platformer playtest.
#
# The runner (PlatformerPlaytest.gd) hands this body one waypoint at a
# time: a landing point on the next platform plus that platform's span,
# then the goal. The body walks toward the waypoint and jumps when it is
# 45-88 px short of the platform's near edge, so the arc clears the edge
# instead of bonking the underside. (A distance-to-target window does
# not work: the body covers the approach distance while falling from its
# spawn, and aiming at a point overhead deadlocks it under the platform.)
# While airborne the horizontal direction stays locked to the direction
# of the jump; steering mid-flight toward a waypoint behind the arc
# traps the body hopping in place.
#
# Godot 4 movement model (docs: "Using CharacterBody2D"):
# - velocity is a property of the body; move_and_slide() takes no
#   arguments, applies delta itself, and updates is_on_floor().
# - Gravity is never applied for you. Add get_gravity() * delta while
#   airborne (get_gravity() exists since 4.3 and respects the project
#   default of 980 px/s^2 plus any gravity areas).

@export var speed := 180.0
@export var jump_velocity := -560.0

var target := Vector2.ZERO
var target_span := Rect2()
var has_target := false
var air_dir := 0.0
var ground_time := 0.0


func set_target(point: Vector2, span: Rect2 = Rect2()) -> void:
	target = point
	target_span = span
	has_target = true


func clear_target() -> void:
	has_target = false


func _physics_process(delta: float) -> void:
	if not is_on_floor():
		velocity += get_gravity() * delta
		ground_time = 0.0
	else:
		ground_time += delta
		air_dir = 0.0

	if has_target:
		var dx := target.x - global_position.x
		var dir := 0.0
		if absf(dx) > 6.0:
			dir = signf(dx)
		elif target.y < global_position.y - 30.0 and is_on_floor():
			# Parked under the target platform: walk out from under it so
			# a fresh approach can line up a jump.
			dir = 1.0
		if air_dir != 0.0:
			dir = air_dir
		velocity.x = dir * speed
		if is_on_floor() and dir != 0.0 and target.y < global_position.y - 30.0:
			var jump_now := false
			if target_span.has_area():
				var near_edge := target_span.position.x if dir > 0.0 else target_span.end.x
				var gap := (near_edge - global_position.x) * dir
				jump_now = gap >= 45.0 and gap <= 88.0
			else:
				var adx := absf(dx)
				jump_now = adx >= 70.0 and adx <= 175.0
			if jump_now or ground_time > 1.2:
				velocity.y = jump_velocity
				air_dir = dir
				ground_time = 0.0
	else:
		velocity.x = move_toward(velocity.x, 0.0, speed)

	move_and_slide()
