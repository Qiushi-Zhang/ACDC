"""Occurrence identity and conservative intermediate-pose bookkeeping.

Reusing a physical occurrence in a move is not installing a second copy.
Unspecified reorientation/parking cannot leave a certified final-pose obstacle.
This module certifies neither motion paths nor subassembly rigidity.
"""
from collections import Counter


class AssemblyState:
    def __init__(self, occurrences):
        self.occurrences = set(occurrences)
        self.present = set()
        self.unknown_pose = set()
        self.seen = set()
        self.duplicate_references = []
        self.unknown_references = []
        self.invalid_moves = []

    def observe(self, operation):
        ids = operation.get('instances', [])
        self.duplicate_references.extend(
            (operation['id'], key) for key, n in Counter(ids).items() if n > 1)
        self.unknown_references.extend(
            (operation['id'], key) for key in ids if key not in self.occurrences)
        return set(ids) & self.occurrences

    def reorient(self, operation):
        ids = self.observe(operation)
        self.invalid_moves.extend((operation['id'], key) for key in ids - self.present)
        self.unknown_pose.update(ids & self.present)

    def remove(self, operation):
        ids = self.observe(operation)
        self.invalid_moves.extend((operation['id'], key) for key in ids - self.present)
        self.present.difference_update(ids)
        self.unknown_pose.difference_update(ids)

    def place(self, operation, final_pose_declared):
        ids = self.observe(operation)
        self.seen.update(ids)
        self.present.update(ids)
        if final_pose_declared:
            self.unknown_pose.difference_update(ids)
        else:
            self.unknown_pose.update(ids)

    def coverage(self):
        return (self.present == self.occurrences and not self.duplicate_references
                and not self.unknown_references and not self.invalid_moves)
