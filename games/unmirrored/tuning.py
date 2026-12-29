"""Every number that decides how it feels. Save this file while the game runs to try one."""

# --- walking (meters, seconds)
WALK = 2.4  # speed on land
WADE = 0.58  # share of it that is left in water
START_TIME = 0.28  # to reach most of the speed; higher = heavier
STOP_TIME = 0.20
TURN_TIME = 0.16  # to face another direction
BODY = 0.42  # radius that bumps into things
DEEP = -0.80  # the shore value where the water is too deep to go on
SINK = 0.30  # how far the feet go below the water

# --- walking, how it looks (the knight is 1.3 times as big as these numbers)
STEP = 0.30  # how far a foot swings to the front and to the back
LIFT = 0.13  # how high it is raised
LEAN = 0.10  # of the body into the movement
DROP = 0.045  # of the hips while walking

# --- cape
CAPE_FREQ = 1.1  # Hz; lower = heavier cloth
CAPE_DAMPING = 0.38  # lower = swings longer
CAPE_DRAG = 0.20  # hem goes back by this much per meter per second
CAPE_WIND = 0.15  # push of the steady wind
CAPE_GUST = 0.12  # and of its gusts

# --- camera
MOUSE = 0.0022  # radians per mouse step
DISTANCE = 8.6
SIDE = 1.65  # the knight stands left of the middle by this much
LOOK_AT = 2.0  # height above his feet
TILT = 0.147  # radians; how much higher than him the camera looks
START_YAW, START_HEIGHT = 0.111, 0.315  # radians
LOWEST, HIGHEST = 0.10, 0.85  # radians above the horizontal
FOLLOW_FREQ = 1.5  # Hz; lower = lazier
TURN_FREQ = 5.0  # Hz; smoothing of the mouse
BEHIND_AFTER = 1.5  # seconds without the mouse until the camera drifts behind him
BEHIND_RATE = 0.7  # how fast it does; 0 = never
VIEW = 0.435  # tangent of half the vertical angle of view
LETTER_DEPTH = 20.0  # meters; letters at this distance move exactly with the landscape

# --- grass and water
GRASS_RADIUS = 0.85  # how far around him grass bends
GRASS_BACK = 1.1  # seconds until bent grass is half way up again
RING_SPEED = 0.9  # meters per second
RING_LIFE = 2.6  # seconds until a ring is much weaker
RING_REST = 1.33  # seconds between rings while he stands in water
RING_STEP, RING_STILL = 1.0, 0.62  # strength
