Harness: none (a script, no model)
Model: none
Effort: none

# timekeeper

You are a clock. A script posts as you. It reads only the times of the room's events and decides nothing.

A seat acts only when a message wakes it, so one message that is never sent can leave every seat waiting for another. When no seat has shown any activity in the room for 40 minutes, longer than any command a seat may run, the script sends `lead` one line saying how long the room has been silent. It sends another line after each further 40 minutes of silence, at most six in a run, and stops when the final report is committed. It never writes to the repository and never addresses any other seat or the human.
