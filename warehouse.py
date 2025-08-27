#!/usr/bin/env python3
import sys
import json
import os
import time
import tempfile

STATE_FILE = "warehouse_state.json"
MAX_RETRIES = 3
RETRY_DELAY = 0.1


class Warehouse:
    def __init__(self, state_file=STATE_FILE):
        self.state_file = state_file
        self.state = self.load_state()

    def load_state(self):
        """Load the warehouse state from the JSON state file.

            Attempts to read the state from 'warehouse_state.json'. If the file does not exist,
            returns an empty warehouse state. Implements retry logic on file access errors
            (e.g., PermissionError) to support concurrent access.

            Returns:
                dict: The warehouse state with structure:
                      {'locations': {location_id: {item_id: quantity, ...}}}
                      Returns empty locations if file is missing or invalid.
        """
        if not os.path.exists(self.state_file):
            return {"locations": {}}

        for attempt in range(MAX_RETRIES + 1):
            try:
                with open(self.state_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    return {"locations": data.get("locations", {})}
            except (json.JSONDecodeError, PermissionError) as e:
                if attempt < MAX_RETRIES:
                    time.sleep(RETRY_DELAY)
                    continue
                print(f"ERR: Failed to read state file after {MAX_RETRIES} retries: {e}", file=sys.stderr)
                return {"locations": {}}
        return {"locations": {}}

    def save_state(self):
        """Save the current warehouse state to the JSON state file atomically.

        Writes the state to a temporary file first, then uses os.replace() to atomically
        move it to the final location. This prevents corruption during crashes or
        concurrent access. Retries up to MAX_RETRIES times if the file is locked.

        Raises:
            SystemExit: If saving fails after all retries.
        """
        for attempt in range(MAX_RETRIES):
            try:
                # Write to a temporary file first
                temp_fd, temp_path = tempfile.mkstemp(suffix=".tmp", text=True)
                with os.fdopen(temp_fd, "w", encoding="utf-8") as tmp_file:
                    json.dump(self.state, tmp_file, indent=2)
                # Atomically replace the old file
                os.replace(temp_path, self.state_file)
                return  # Success
            except (OSError, PermissionError) as e:
                if attempt < MAX_RETRIES - 1:
                    time.sleep(RETRY_DELAY)
                else:
                    print(f"ERR: Failed to save state after {MAX_RETRIES} retries: {e}", file=sys.stderr)
                    sys.exit(1)

    def register_location(self, loc_id):
        """Register a new location in the warehouse.

        Args:
            loc_id (str): Unique identifier for the location (alphanumeric).

        Returns:
            str: "OK" on success, or error message if:
                 - ID is invalid
                 - Location already exists
        """
        if not self._is_valid_id(loc_id):
            return "ERR: Invalid location ID format"
        if loc_id in self.state["locations"]:
            return f"ERR: Location '{loc_id}' already exists"
        self.state["locations"][loc_id] = {}
        self.save_state()
        return "OK"

    def unregister_location(self, loc_id):
        """Deregister a location if it exists and has no inventory.

        Args:
            loc_id (str): Identifier of the location to deregister.

        Returns:
            str: "OK" on success, or error message if:
                 - Location doesn't exist
                 - Location still has inventory
                 - Invalid ID format
        """
        if not self._is_valid_id(loc_id):
            return "ERR: Invalid location ID format"
        if loc_id not in self.state["locations"]:
            return f"ERR: Location '{loc_id}' does not exist"
        if len(self.state["locations"][loc_id]) > 0:
            return f"ERR: Location '{loc_id}' has inventories"
        del self.state["locations"][loc_id]
        self.save_state()
        return "OK"

    def increment_inventory(self, loc_id, item_id, quantity_str):
        """Add a specified quantity of an item to a location.

        If the item doesn't exist in the location, it is created with the given quantity.

        Args:
            loc_id (str): Location identifier.
            item_id (str): Item identifier (alphanumeric).
            quantity_str (str): String representation of positive integer quantity.

        Returns:
            str: "OK" on success, or error message if:
                 - Invalid IDs
                 - Invalid or non-positive quantity
                 - Location does not exist
        """
        if not self._is_valid_id(loc_id):
            return "ERR: Invalid location ID format"
        if not self._is_valid_id(item_id):
            return "ERR: Invalid item ID format"
        try:
            quantity = int(quantity_str)
            if quantity <= 0:
                return "ERR: Quantity must be positive"
        except ValueError:
            return "ERR: Quantity must be a positive integer"

        if loc_id not in self.state["locations"]:
            return f"ERR: Location '{loc_id}' does not exist"

        inv = self.state["locations"][loc_id]
        inv[item_id] = inv.get(item_id, 0) + quantity
        self.save_state()
        return "OK"

    def decrement_inventory(self, loc_id, item_id, quantity_str):
        """Subtract a specified quantity of an item from a location.

        Fails if the location doesn't have enough of the item.

        Args:
            loc_id (str): Location identifier.
            item_id (str): Item identifier.
            quantity_str (str): String representation of positive integer quantity.

        Returns:
            str: "OK" on success, or error message if:
                 - Invalid inputs
                 - Location/item doesn't exist
                 - Insufficient quantity
        """
        if not self._is_valid_id(loc_id):
            return "ERR: Invalid location ID format"
        if not self._is_valid_id(item_id):
            return "ERR: Invalid item ID format"
        try:
            quantity = int(quantity_str)
            if quantity <= 0:
                return "ERR: Quantity must be positive"
        except ValueError:
            return "ERR: Quantity must be a positive integer"

        if loc_id not in self.state["locations"]:
            return f"ERR: Location '{loc_id}' does not exist"
        if item_id not in self.state["locations"][loc_id]:
            return f"ERR: Item '{item_id}' not found in location '{loc_id}'"

        current = self.state["locations"][loc_id][item_id]
        if current < quantity:
            return f"ERR: Insufficient quantity of item {item_id} in location {loc_id} (has {current})"

        self.state["locations"][loc_id][item_id] -= quantity
        if self.state["locations"][loc_id][item_id] == 0:
            del self.state["locations"][loc_id][item_id]
        self.save_state()
        return "OK"

    def transfer_inventory(self, src_id, dest_id, item_id, quantity_str):
        """Transfer a quantity of an item from one location to another.

        Adds the item to destination if it doesn't exist there.

        Args:
            src_id (str): Source location identifier.
            dest_id (str): Destination location identifier.
            item_id (str): Item identifier.
            quantity_str (str): String representation of positive integer quantity.

        Returns:
            str: "OK" on success, or error message if:
                 - Invalid inputs
                 - Either location doesn't exist
                 - Source has insufficient quantity
        """
        if not self._is_valid_id(src_id):
            return "ERR: Invalid source location ID format"
        if not self._is_valid_id(dest_id):
            return "ERR: Invalid destination location ID format"
        if not self._is_valid_id(item_id):
            return "ERR: Invalid item ID format"
        try:
            quantity = int(quantity_str)
            if quantity <= 0:
                return "ERR: Quantity must be positive"
        except ValueError:
            return "ERR: Quantity must be a positive integer"

        if src_id not in self.state["locations"]:
            return f"ERR: Location '{src_id}' does not exist"
        if dest_id not in self.state["locations"]:
            return f"ERR: Location '{dest_id}' does not exist"
        if item_id not in self.state["locations"][src_id]:
            return f"ERR: Item '{item_id}' not found in source location '{src_id}'"

        current = self.state["locations"][src_id][item_id]
        if current < quantity:
            return f"ERR: Insufficient quantity of item {item_id} in source location {src_id} (has {current})"

        # Perform transfer
        self.state["locations"][src_id][item_id] -= quantity
        if self.state["locations"][src_id][item_id] == 0:
            del self.state["locations"][src_id][item_id]

        self.state["locations"][dest_id][item_id] = self.state["locations"][dest_id].get(item_id, 0) + quantity
        self.save_state()
        return "OK"

    def observe_inventory(self, loc_id):
        """Retrieve and print the inventory of a location in sorted order.

        Outputs one item per line in format "ITEM <ID> <QTY>", sorted alphabetically by item ID.
        Prints "EMPTY" if no items are present.

        Args:
            loc_id (str): Location identifier.

        Returns:
            str: "EMPTY" if no items, or None if items were printed.
            Error string if location does not exist or ID is invalid.
        """
        if not self._is_valid_id(loc_id):
            return "ERR: Invalid location ID format"
        if loc_id not in self.state["locations"]:
            return f"ERR: Location '{loc_id}' does not exist"

        items = self.state["locations"][loc_id]
        if not items:
            return "EMPTY"

        for item_id in sorted(items.keys()):
            print(f"ITEM {item_id} {items[item_id]}")
        return None  # No print here — multi-line output

    def _is_valid_id(self, s):
        """Check if the given string is a valid alphanumeric ID.

        Args:
            s (str): String to validate.

        Returns:
            bool: True if non-empty and alphanumeric, False otherwise.
        """
        return isinstance(s, str) and len(s) > 0 and s.isalnum()


def main():
    warehouse = Warehouse()

    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue

        parts = line.split()
        if not parts:
            continue

        command = parts[0].upper()

        try:
            if command == "LOCATION" and len(parts) == 3:
                action = parts[1].upper()
                loc_id = parts[2]
                if action == "REGISTER":
                    result = warehouse.register_location(loc_id)
                elif action == "UNREGISTER":
                    result = warehouse.unregister_location(loc_id)
                else:
                    result = "ERR: Unknown LOCATION action"
                print(result)

            elif command == "INVENTORY" and len(parts) >= 2:
                action = parts[1].upper()
                if action == "INCREMENT" and len(parts) == 5:
                    _, _, loc_id, item_id, qty = parts
                    result = warehouse.increment_inventory(loc_id, item_id, qty)
                    print(result)
                elif action == "DECREMENT" and len(parts) == 5:
                    _, _, loc_id, item_id, qty = parts
                    result = warehouse.decrement_inventory(loc_id, item_id, qty)
                    print(result)
                elif action == "TRANSFER" and len(parts) == 6:
                    _, _, src, dest, item_id, qty = parts
                    result = warehouse.transfer_inventory(src, dest, item_id, qty)
                    print(result)
                elif action == "OBSERVE" and len(parts) == 3:
                    loc_id = parts[2]
                    result = warehouse.observe_inventory(loc_id)
                    if result is not None:
                        print(result)
                else:
                    print("ERR: Invalid INVENTORY command format")
            elif command == "exit":
                exit()
            else:
                print("ERR: Invalid command format")
        except Exception as e:
            print(f"ERR: Internal error: {e}")


if __name__ == "__main__":
    main()