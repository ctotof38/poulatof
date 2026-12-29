import ephem
from datetime import datetime, timezone
import threading
import logging

logger = logging.getLogger('automatic_door')


class AutomaticControl:
    def __init__(self, configuration, motor):
        try:
            self.delta = configuration['security_time']
        except KeyError:
            self.delta = 1800
        self.longitude = configuration['longitude']
        self.latitude = configuration['latitude']
        self.open_timeout = configuration['open_timeout'] + 1
        self.close_timeout = configuration['close_timeout'] + 1
        self.motor = motor
        self.timer = None
        self._stop_event = threading.Event()

    # first is set to False when call after automatic open/close door, to not open/close door a new time
    def automatic_control(self, first=True):
        observer = ephem.Observer()
        observer.lat, observer.lon = self.latitude, self.longitude
        observer.date = ephem.Date(datetime.now(timezone.utc))

        next_goodbye_sun = observer.next_setting(ephem.Sun()).datetime().replace(tzinfo=timezone.utc)
        security_time = next_goodbye_sun.timestamp() + self.delta
        next_goodbye_sun = datetime.fromtimestamp(security_time, timezone.utc)

        next_hello_sun = observer.next_rising(ephem.Sun()).datetime().replace(tzinfo=timezone.utc)
        today = datetime.now(timezone.utc)

        if next_hello_sun < next_goodbye_sun:
            if first:
                # in this case, door must be closed
                self.motor.close_door()
            logger.info("next open UTC: " + str(next_hello_sun))
            next_time = (next_hello_sun - today).total_seconds()
            self.timer = threading.Timer(next_time, self.open_door)
            self.timer.start()
        else:
            if first:
                # in this case, door must be opened
                self.motor.open_door()
            logger.info("next close UTC: " + str(next_goodbye_sun))
            next_time = (next_goodbye_sun - today).total_seconds()
            self.timer = threading.Timer(next_time, self.close_door)
            self.timer.start()

    def open_door(self):
        logger.debug("automatic open door")
        self.motor.open_door()
        # wait at least max_time + delta, if not, next automatic_control
        # should send command to motor if sensor is not reached
        # time.sleep(self.motor.open_timeout + self.open_timeout)
        # self.automatic_control(first=False)
        self._stop_event.wait(timeout=self.motor.open_timeout + self.open_timeout)
        if not self._stop_event.is_set():
            self.automatic_control(first=False)

    def close_door(self):
        logger.debug("automatic close door")
        self.motor.close_door()
        # time.sleep(self.motor.close_timeout + self.close_timeout)
        # self.automatic_control(first=False)

        self._stop_event.wait(timeout=self.motor.close_timeout + self.close_timeout)
        if not self._stop_event.is_set():
            self.automatic_control(first=False)

    def stop(self):
        self._stop_event.set()
        if self.timer:
            self.timer.cancel()
            self.timer = None
