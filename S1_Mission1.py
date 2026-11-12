from pybricks.hubs import PrimeHub
from pybricks.pupdevices import Motor
from pybricks.parameters import Port, Direction, Button, Stop as StopMode
from pybricks.robotics import DriveBase
from pybricks.tools import wait

hub = PrimeHub()

# 1. IMU & Hardware Initialization
print("Calibrating Gyro - Keep robot still!")
wait(500)
# Wait until the hub is completely stationary before zeroing heading
while any(abs(rate) > 2 for rate in hub.imu.angular_velocity()):
    wait(10)
hub.imu.reset_heading(0)

left_motor = Motor(Port.B, Direction.COUNTERCLOCKWISE)
right_motor = Motor(Port.F)
drive_base = DriveBase(left_motor, right_motor, wheel_diameter=88, axle_track=107)

DEFAULT_STRAIGHT_ACCEL = 350
DEFAULT_TURN_ACCEL = 200
drive_base.settings(
    straight_speed=500,
    straight_acceleration=DEFAULT_STRAIGHT_ACCEL,
    turn_rate=300,
    turn_acceleration=DEFAULT_TURN_ACCEL
)
drive_base.use_gyro(True)
yaw_correction_enabled = True

motor_a = Motor(Port.A)
motor_b = Motor(Port.E, Direction.COUNTERCLOCKWISE)

# Global state variables for saved angles and cumulative heading tracking
saved_pos_a = 0
saved_pos_b = 0
target_heading = 0

class MissionAborted(Exception):
    pass

def save_motor_positions():
    """Saves the current angles of motor_a and motor_b."""
    global saved_pos_a, saved_pos_b
    saved_pos_a = motor_a.angle()
    saved_pos_b = motor_b.angle()
    print(f">>> Saved Positions | Motor A: {saved_pos_a} deg, Motor B: {saved_pos_b} deg")

def reset_motor_positions(speed=500):
    """Moves motor_a and motor_b back to their saved positions simultaneously and holds."""
    print(f">>> Resetting Motors to A: {saved_pos_a} deg, B: {saved_pos_b} deg...")
    motor_a.run_target(speed, saved_pos_a, then=StopMode.HOLD, wait=False)
    motor_b.run_target(speed, saved_pos_b, then=StopMode.HOLD, wait=False)
    wait_for_move(motor_a)
    wait_for_move(motor_b)
    print(">>> Reset Complete.")

def check_left_button_reset_and_exit():
    """Checks if the left hub button is pressed; if so, resets motors and stops the program."""
    if Button.LEFT in hub.buttons.pressed():
        print(">>> Left Hub Button Pressed! Resetting motors and stopping program...")
        drive_base.stop()
        hub.speaker.beep(400, 150)
        motor_a.run_target(500, saved_pos_a, then=StopMode.COAST, wait=False)
        motor_b.run_target(500, saved_pos_b, then=StopMode.COAST, wait=True)
        motor_a.run_target(500, saved_pos_a, then=StopMode.COAST, wait=True)
        motor_a.stop()
        motor_b.stop()
        raise SystemExit

def wait_for_move(device):
    """Waits for a non-blocking DriveBase or Motor move to finish, or aborts on Right button."""
    while not device.done():
        if Button.RIGHT in hub.buttons.pressed():
            drive_base.stop()
            motor_a.stop()
            motor_b.stop()
            hub.speaker.beep(250, 200)
            print(">>> Mission Aborted by Right Button!")
            while Button.RIGHT in hub.buttons.pressed():
                wait(10)
            raise MissionAborted
        check_left_button_reset_and_exit()
        wait(10)

# 2. Improved Autonomous Wrapper Functions

def Drive(speed, distance_cm, then=StopMode.HOLD):
    """Drives straight using Gyro yaw correction and holds position on stop."""
    drive_base.settings(straight_speed=min(abs(speed), 800))
    drive_base.straight(distance_cm * 10, then=then, wait=False)
    wait_for_move(drive_base)

def Rotate(speed, angle_deg, then=StopMode.HOLD):
    """Turns relative degrees using Pybricks' native 1000Hz Gyro PID controller."""
    global target_heading
    target_heading += angle_deg
    drive_base.settings(turn_rate=min(abs(speed), 500))
    drive_base.turn(angle_deg, then=then, wait=False)
    wait_for_move(drive_base)
    wait(50)

def RotateToHeading(speed, absolute_heading_deg):
    """Turns to an exact compass angle relative to the robot's initial starting position."""
    global target_heading
    target_heading = absolute_heading_deg
    turn_error = absolute_heading_deg - hub.imu.heading()
    drive_base.settings(turn_rate=min(abs(speed), 500))
    drive_base.turn(turn_error, then=StopMode.HOLD, wait=False)
    wait_for_move(drive_base)
    wait(50)

def SquareOnWall(speed=-150, duration_ms=500, new_heading=None):
    """Backs or drives gently into a wall to physically square the robot and resync heading."""
    prev_gyro = yaw_correction_enabled
    drive_base.use_gyro(False)
    drive_base.drive(speed, 0)
    elapsed = 0
    while elapsed < duration_ms:
        if Button.RIGHT in hub.buttons.pressed():
            drive_base.stop()
            raise MissionAborted
        wait(10)
        elapsed += 10
    drive_base.stop()
    wait(100)
    if new_heading is not None:
        hub.imu.reset_heading(new_heading)
    drive_base.use_gyro(prev_gyro)

def LeftAttachmentRotate(speed, angle_deg, stall_safe=True):
    """Rotates Motor B by relative angle. If stall_safe=True, prevents hanging if blocked."""
    target = motor_b.angle() + angle_deg
    motor_b.run_angle(abs(speed) * 10, angle_deg, then=StopMode.HOLD, wait=False)
    while not motor_b.done():
        if stall_safe and motor_b.stalled():
            print(f">>> Left Attachment stalled at {motor_b.angle()} deg (Target: {target} deg)")
            motor_b.hold()
            break
        if Button.RIGHT in hub.buttons.pressed():
            drive_base.stop()
            motor_a.stop()
            motor_b.stop()
            raise MissionAborted
        check_left_button_reset_and_exit()
        wait(10)

def RightAttachmentRotate(speed, angle_deg, stall_safe=True):
    """Rotates Motor A by relative angle. If stall_safe=True, prevents hanging if blocked."""
    target = motor_a.angle() + angle_deg
    motor_a.run_angle(abs(speed) * 10, angle_deg, then=StopMode.HOLD, wait=False)
    while not motor_a.done():
        if stall_safe and motor_a.stalled():
            print(f">>> Right Attachment stalled at {motor_a.angle()} deg (Target: {target} deg)")
            motor_a.hold()
            break
        if Button.RIGHT in hub.buttons.pressed():
            drive_base.stop()
            motor_a.stop()
            motor_b.stop()
            raise MissionAborted
        check_left_button_reset_and_exit()
        wait(10)

def AttachmentReset(use_hard_stop=True, duty_limit=35):
    """
    Zeroes both attachment motors.
    If use_hard_stop=True, gently drives motors into their mechanical stop at low torque
    (35% duty limit) so gears NEVER slip, backs off 4 degrees, and zeroes the encoders!
    """
    if use_hard_stop:
        print(">>> Homing attachments against physical stops (low torque)...")
        # Nudge forward slightly first in case already resting on stop
        motor_b.run_angle(300, 15, wait=False)
        motor_a.run_angle(300, 15, wait=True)
        wait_for_move(motor_b)

        # Gently stall into mechanical stop without stripping gears
        motor_b.run_until_stalled(-250, then=StopMode.COAST, duty_limit=duty_limit)
        motor_a.run_until_stalled(-250, then=StopMode.COAST, duty_limit=duty_limit)

        # Back off 4 degrees to relieve gear tooth tension and lock zero point
        motor_b.run_angle(200, 4, then=StopMode.HOLD, wait=False)
        motor_a.run_angle(200, 4, then=StopMode.HOLD, wait=True)
        wait_for_move(motor_b)

        motor_a.reset_angle(0)
        motor_b.reset_angle(0)
        save_motor_positions()
        print(">>> Attachments calibrated and zeroed at 0 deg!")
    else:
        LeftAttachmentRotate(400, 30)
        RightAttachmentRotate(400, 30)
        LeftAttachmentRotate(400, -180)
        RightAttachmentRotate(400, -180)
        save_motor_positions()

def ToggleYawCorrection(state):
    global yaw_correction_enabled
    yaw_correction_enabled = state
    drive_base.use_gyro(state)

def Stop(hold_wheels=False):
    drive_base.stop()
    if hold_wheels:
        left_motor.hold()
        right_motor.hold()
    motor_a.stop()
    motor_b.stop()

# 3. Mission Sequence
def run_recording():
    
    # Calibrate attachments against hard stops and save 0 deg position
    AttachmentReset(use_hard_stop=True, duty_limit=35)

    # Lever1
    Drive(420, 6)
    Rotate(60, -61)
    Drive(420, 43)
    RightAttachmentRotate(400, 280)
    Rotate(100, -8)
    
    Drive(100, 10)
    RightAttachmentRotate(5, -125)
    
    # Lever2
    Rotate(150, 5)
    
    RightAttachmentRotate(100, 30)
    Drive(100, 2)
    RightAttachmentRotate(100, 60)
    Drive(100, -3)
    Rotate(150, 40)
    RightAttachmentRotate(100, -150)
    
    # Leafcutter
    Drive(250, 25)
    Rotate(100, 60)
    Drive(200, 20)
    Drive(50, 12)
    
    # Hit the dirt window
    Drive(50, -5)
    Rotate(100, 90)
    Drive(220, 12)
    Drive(200, -10)
    
    # Tree stick up
    Rotate(220, -30)
    LeftAttachmentRotate(100, 340)
    Drive(220, 35)
    LeftAttachmentRotate(100, -120)    
    LeftAttachmentRotate(100, 120)
    
    # Mycelium
    Drive(50, -7)
    LeftAttachmentRotate(100, -180)
    RightAttachmentRotate(100, 45)
    Rotate(90, -90)
    Drive(50, -2)
    RightAttachmentRotate(100, 180)
    Rotate(100, -45)
    Drive(300, -18)
    Drive(100, 10)
    Rotate(100, 30)
    Drive(800, -75)
    
    reset_motor_positions() 
    
    Stop()

# 4. Safe Execution Wrapper
print("\n>>> Running recording...")
hub.imu.reset_heading(0)
target_heading = 0
wait(100)

try:
    run_recording()
    print(">>> Recording finished.")
except MissionAborted:
    print(">>> Mission stopped safely. Press Left Button to reset and exit.")

while True:
    check_left_button_reset_and_exit()
    wait(50)