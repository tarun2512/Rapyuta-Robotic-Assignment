# Rapyuta Robotics – Backend Code Assignment  
**Warehouse Location & Inventory Management Tool**

This is a command-line tool that manages warehouse locations and their inventories. It supports registering locations, tracking item quantities, transferring stock, and observing inventory — all with persistent state using a JSON file.

Built in **Python 3** using only the **standard library**, this solution is cross-platform (Windows/Linux/macOS), thread-safe, and handles concurrent access safely.

---

## 🧠 Design Decisions

### Data Structures
- **State Model**:  
  The warehouse state is stored as a nested dictionary:
  ```json
  {
    "locations": {
      "LA": {
        "IA": 5,
        "IB": 3
      },
      "LB": {}
    }
  }
