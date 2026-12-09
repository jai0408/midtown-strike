class_name WeaponSet
extends RefCounted
## Loadout + ammo + fire timing for one soldier: primary (rifle or sniper), pistol, knife.

signal changed

var slots: Array[int] = []
var index := 0
var mag := {}
var reserve := {}
var cooldown := 0.0
var reload_left := 0.0
var swap_left := 0.0

const SWAP_TIME := 0.45


func _init(primary: int = Tuning.Weapon.RIFLE) -> void:
	slots = [primary, Tuning.Weapon.PISTOL, Tuning.Weapon.KNIFE]
	refill()


func refill() -> void:
	for w in slots:
		var spec := Tuning.weapon(w)
		mag[w] = spec["mag"]
		reserve[w] = spec["reserve"]
	index = 0
	cooldown = 0.0
	reload_left = 0.0
	swap_left = 0.0
	changed.emit()


func current() -> int:
	return slots[index]


func spec() -> Dictionary:
	return Tuning.weapon(current())


func is_reloading() -> bool:
	return reload_left > 0.0


func reload_progress() -> float:
	var total: float = spec()["reload"]
	return 0.0 if total <= 0.0 or reload_left <= 0.0 else 1.0 - reload_left / total


func tick(delta: float) -> void:
	cooldown = maxf(cooldown - delta, 0.0)
	swap_left = maxf(swap_left - delta, 0.0)
	if reload_left > 0.0:
		reload_left -= delta
		if reload_left <= 0.0:
			_finish_reload()


func can_fire() -> bool:
	if cooldown > 0.0 or swap_left > 0.0 or reload_left > 0.0:
		return false
	return current() == Tuning.Weapon.KNIFE or mag[current()] > 0


## Spends one round (or one knife swing) and starts the fire-rate cooldown. False if it cannot fire.
func try_consume() -> bool:
	if not can_fire():
		return false
	var w := current()
	if w != Tuning.Weapon.KNIFE:
		mag[w] -= 1
	cooldown = 60.0 / float(spec()["rpm"])
	changed.emit()
	return true


func needs_reload() -> bool:
	var w := current()
	return w != Tuning.Weapon.KNIFE and mag[w] == 0 and reserve[w] > 0


func start_reload() -> bool:
	var w := current()
	if w == Tuning.Weapon.KNIFE or reload_left > 0.0:
		return false
	if mag[w] >= spec()["mag"] or reserve[w] <= 0:
		return false
	reload_left = spec()["reload"]
	changed.emit()
	return true


func select(slot: int) -> void:
	if slot < 0 or slot >= slots.size() or slot == index:
		return
	index = slot
	reload_left = 0.0
	swap_left = SWAP_TIME
	changed.emit()


## Cycles primary <-> pistol (the knife has its own button).
func swap() -> void:
	select(1 if index == 0 else 0)


func _finish_reload() -> void:
	reload_left = 0.0
	var w := current()
	var need: int = spec()["mag"] - mag[w]
	var take: int = mini(need, reserve[w])
	mag[w] += take
	reserve[w] -= take
	changed.emit()
