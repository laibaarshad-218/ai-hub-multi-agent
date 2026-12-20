"""
AI HUB - Multi-Agent Assistant   (DSA Final Project)
Topics: Hash Map, Graph (BFS/DFS/shortest path), Tree (BST), Linked Lists
        (Singly/Doubly/Circular), Binary Search (iter + recursive), Time Complexity
"""
import time
import random

# ------------------------------------------------------------------
# 1. DATA: 30 AI tools (name, agent category)
# ------------------------------------------------------------------
TOOLS = [
    ("Midjourney", "Image"), ("DALL-E 3", "Image"), ("Leonardo AI", "Image"),
    ("Adobe Firefly", "Image"), ("Canva AI", "Image"),
    ("HeyGen", "Video"), ("Pictory", "Video"), ("Invideo AI", "Video"),
    ("Runway ML", "Video"), ("Synthesia", "Video"),
    ("GitHub Copilot", "Code"), ("Cursor", "Code"), ("Replit Agent", "Code"),
    ("Blackbox AI", "Code"), ("Codeium", "Code"),
    ("ChatGPT", "Writing"), ("Claude", "Writing"), ("Jasper", "Writing"),
    ("Grammarly", "Writing"), ("Copy.ai", "Writing"),
    ("Perplexity", "Research"), ("You.com", "Research"), ("Notion AI", "Research"),
    ("Ahrefs", "Marketing"), ("SEMrush", "Marketing"), ("HubSpot AI", "Marketing"),
    ("Apollo AI", "Marketing"),
    ("Figma AI", "Design"), ("Looka", "Design"), ("Uizard", "Design"),
]


# ------------------------------------------------------------------
# 2. HASH MAP (chaining for collision handling)
# ------------------------------------------------------------------
class HashMap:
    def __init__(self, size=11):
        self.size = size
        self.buckets = [[] for _ in range(size)]   # each bucket = chain
        self.count = 0
        self.collisions = 0

    def _hash(self, key):                          # polynomial hash function
        h = 0
        for ch in key:
            h = (h * 31 + ord(ch)) % self.size
        return h

    def put(self, key, value):                     # avg O(1)
        i = self._hash(key)
        for pair in self.buckets[i]:
            if pair[0] == key:
                pair[1] = value
                return
        if self.buckets[i]:
            self.collisions += 1
        self.buckets[i].append([key, value])
        self.count += 1

    def get(self, key):                            # avg O(1), worst O(n)
        for k, v in self.buckets[self._hash(key)]:
            if k == key:
                return v
        return None

    def show(self):
        for i, chain in enumerate(self.buckets):
            print(f"  [{i:2}] -> " + " -> ".join(k for k, _ in chain) if chain else f"  [{i:2}] -> empty")
        print(f"  Keys: {self.count} | Collisions handled by chaining: {self.collisions}")


# ------------------------------------------------------------------
# 3. LINKED LISTS
# ------------------------------------------------------------------
class SNode:
    def __init__(self, data):
        self.data, self.next = data, None


class SinglyLinkedList:                            # prompt history
    def __init__(self):
        self.head = None

    def insert_end(self, data):                    # O(n)
        node = SNode(data)
        if not self.head:
            self.head = node
            return
        cur = self.head
        while cur.next:
            cur = cur.next
        cur.next = node

    def delete(self, data):                        # O(n)
        cur, prev = self.head, None
        while cur:
            if cur.data == data:
                if prev:
                    prev.next = cur.next
                else:
                    self.head = cur.next
                return True
            prev, cur = cur, cur.next
        return False

    def reverse(self):                             # O(n), O(1) space
        prev, cur = None, self.head
        while cur:
            cur.next, prev, cur = prev, cur, cur.next
        self.head = prev

    def to_list(self):
        out, cur = [], self.head
        while cur:
            out.append(cur.data)
            cur = cur.next
        return out


class DNode:
    def __init__(self, data):
        self.data, self.prev, self.next = data, None, None


class DoublyLinkedList:                            # back / forward navigation
    def __init__(self):
        self.current = None

    def visit(self, data):                         # O(1)
        node = DNode(data)
        if self.current:
            self.current.next = node               # drops old forward history
            node.prev = self.current
        self.current = node

    def back(self):                                # O(1)
        if self.current and self.current.prev:
            self.current = self.current.prev
            return self.current.data
        return None

    def forward(self):                             # O(1)
        if self.current and self.current.next:
            self.current = self.current.next
            return self.current.data
        return None


class CircularLinkedList:                          # keeps only last N prompts
    def __init__(self, capacity=5):
        self.capacity = capacity
        self.tail = None
        self.size = 0

    def add(self, data):                           # O(1) add, O(1) trim
        node = SNode(data)
        if not self.tail:
            node.next = node
            self.tail = node
            self.size = 1
            return
        node.next = self.tail.next                 # new node -> head
        self.tail.next = node
        self.tail = node
        self.size += 1
        if self.size > self.capacity:              # remove oldest (head)
            self.tail.next = self.tail.next.next
            self.size -= 1

    def to_list(self):
        if not self.tail:
            return []
        out, cur = [], self.tail.next
        for _ in range(self.size):
            out.append(cur.data)
            cur = cur.next
        return out


# ------------------------------------------------------------------
# 4. BINARY SEARCH TREE (tool registry)
# ------------------------------------------------------------------
class TNode:
    def __init__(self, key, agent):
        self.key, self.agent = key, agent
        self.left = self.right = None


class BST:
    def __init__(self):
        self.root = None

    def insert(self, key, agent):                  # avg O(log n), worst O(n)
        self.root = self._insert(self.root, key, agent)

    def _insert(self, node, key, agent):
        if not node:
            return TNode(key, agent)
        if key.lower() < node.key.lower():
            node.left = self._insert(node.left, key, agent)
        elif key.lower() > node.key.lower():
            node.right = self._insert(node.right, key, agent)
        return node

    def search(self, key):                         # avg O(log n)
        cur = self.root
        while cur:
            if key.lower() == cur.key.lower():
                return cur
            cur = cur.left if key.lower() < cur.key.lower() else cur.right
        return None

    def inorder(self, n="ROOT"):                   # sorted output
        n = self.root if n == "ROOT" else n
        return self.inorder(n.left) + [n.key] + self.inorder(n.right) if n else []

    def preorder(self, n="ROOT"):
        n = self.root if n == "ROOT" else n
        return [n.key] + self.preorder(n.left) + self.preorder(n.right) if n else []

    def postorder(self, n="ROOT"):
        n = self.root if n == "ROOT" else n
        return self.postorder(n.left) + self.postorder(n.right) + [n.key] if n else []

    def height(self, n="ROOT"):
        n = self.root if n == "ROOT" else n
        return 1 + max(self.height(n.left), self.height(n.right)) if n else 0


# ------------------------------------------------------------------
# 5. BINARY SEARCH (iterative + recursive) on sorted array
# ------------------------------------------------------------------
def binary_search_iter(arr, target):               # O(log n)
    lo, hi = 0, len(arr) - 1
    while lo <= hi:
        mid = (lo + hi) // 2
        if arr[mid].lower() == target.lower():
            return mid
        if arr[mid].lower() < target.lower():
            lo = mid + 1
        else:
            hi = mid - 1
    return -1


def binary_search_rec(arr, target, lo, hi):        # O(log n), O(log n) stack
    if lo > hi:
        return -1
    mid = (lo + hi) // 2
    if arr[mid].lower() == target.lower():
        return mid
    if arr[mid].lower() < target.lower():
        return binary_search_rec(arr, target, mid + 1, hi)
    return binary_search_rec(arr, target, lo, mid - 1)


# ------------------------------------------------------------------
# 6. GRAPH (agent network): adjacency list, BFS, DFS, shortest path
# ------------------------------------------------------------------
class Graph:
    def __init__(self):
        self.adj = {}

    def add_edge(self, u, v):
        self.adj.setdefault(u, []).append(v)
        self.adj.setdefault(v, [])

    def bfs(self, start):                          # O(V + E)
        seen, queue, order = {start}, [start], []
        while queue:
            u = queue.pop(0)
            order.append(u)
            for v in self.adj[u]:
                if v not in seen:
                    seen.add(v)
                    queue.append(v)
        return order

    def dfs(self, start, seen=None):               # O(V + E)
        seen = seen if seen is not None else set()
        seen.add(start)
        order = [start]
        for v in self.adj[start]:
            if v not in seen:
                order += self.dfs(v, seen)
        return order

    def shortest_path(self, src, dst):             # BFS = shortest (unweighted)
        prev, queue, seen = {}, [src], {src}
        while queue:
            u = queue.pop(0)
            if u == dst:
                path = [dst]
                while path[-1] != src:
                    path.append(prev[path[-1]])
                return path[::-1]
            for v in self.adj[u]:
                if v not in seen:
                    seen.add(v)
                    prev[v] = u
                    queue.append(v)
        return None


# ------------------------------------------------------------------
# 7. AGENTS (simulated) + MASTER AGENT
# ------------------------------------------------------------------
class Agent:
    def __init__(self, name, tools):
        self.name, self.tools = name, tools        # tools: list of tool names

    def run(self, prompt):
        tool = random.choice(self.tools)
        return f"[{self.name} Agent] using '{tool}' -> result generated for: \"{prompt}\""


class MasterAgent:
    def __init__(self):
        # --- build all data structures ---
        self.bst = BST()
        self.sorted_names = []
        by_agent = {}
        for name, agent in TOOLS:
            self.bst.insert(name, agent)
            by_agent.setdefault(agent, []).append(name)
        self.sorted_names = self.bst.inorder()      # sorted array for binary search

        self.agents = {a: Agent(a, t) for a, t in by_agent.items()}

        # keyword -> agent  (HASH MAP)
        self.keywords = HashMap()
        kw = {
            "Image": ["image", "picture", "photo", "draw", "painting", "art"],
            "Video": ["video", "animation", "reel", "movie", "clip"],
            "Code": ["code", "program", "python", "website", "app", "bug"],
            "Writing": ["write", "essay", "article", "email", "story", "text"],
            "Research": ["research", "search", "find", "explain", "summary"],
            "Marketing": ["marketing", "seo", "ads", "sales", "leads"],
            "Design": ["logo", "design", "poster", "ui", "banner"],
        }
        for agent, words in kw.items():
            for w in words:
                self.keywords.put(w, agent)

        # agent network (GRAPH): master -> agents, plus workflow edges
        self.graph = Graph()
        for a in self.agents:
            self.graph.add_edge("Master", a)
        self.graph.add_edge("Research", "Writing")  # research feeds writing
        self.graph.add_edge("Writing", "Image")     # script -> visuals
        self.graph.add_edge("Image", "Video")       # frames -> video
        self.graph.add_edge("Design", "Image")

        # history structures (LINKED LISTS)
        self.history = SinglyLinkedList()
        self.browser = DoublyLinkedList()
        self.recent = CircularLinkedList(5)

    def handle(self, prompt):
        self.history.insert_end(prompt)
        self.browser.visit(prompt)
        self.recent.add(prompt)

        words = prompt.lower().replace(",", " ").replace(".", " ").split()
        chosen = []
        for w in words:                              # O(k) hash lookups
            a = self.keywords.get(w)
            if a and a not in chosen:
                chosen.append(a)
        if not chosen:
            chosen = ["Writing"]                     # default agent
            print("  Master: no keyword matched, using default Writing agent.")

        print(f"  Master: keywords matched agents -> {chosen}")
        for target in chosen:
            if target == "Video":                    # pipeline via BFS shortest path
                pipeline = self.graph.shortest_path("Writing", "Video")
            else:
                pipeline = [target]
            print(f"  Master: pipeline for {target} = {' -> '.join(pipeline)}")
            for step in pipeline:
                print("   ", self.agents[step].run(prompt))


# ------------------------------------------------------------------
# 8. TIME COMPLEXITY DEMO
# ------------------------------------------------------------------
def benchmark():
    n = 1_000_000
    arr = list(range(n))
    target = n - 1                                   # worst case for linear

    t = time.perf_counter()
    for i, x in enumerate(arr):                      # linear search O(n)
        if x == target:
            break
    linear = time.perf_counter() - t

    t = time.perf_counter()
    lo, hi = 0, n - 1
    steps = 0
    while lo <= hi:                                  # binary search O(log n)
        steps += 1
        mid = (lo + hi) // 2
        if arr[mid] == target:
            break
        lo, hi = (mid + 1, hi) if arr[mid] < target else (lo, mid - 1)
    binary = time.perf_counter() - t

    print(f"  n = {n:,}")
    print(f"  Linear search  O(n)     : {linear*1000:.3f} ms")
    print(f"  Binary search  O(log n) : {binary*1000:.5f} ms ({steps} steps)")


def complexity_table():
    print("""
  Operation                     Best      Average    Worst
  ----------------------------------------------------------
  HashMap put/get               O(1)      O(1)       O(n)
  BST insert/search             O(log n)  O(log n)   O(n)
  Binary search                 O(1)      O(log n)   O(log n)
  Linked list insert at end     O(1)*     O(n)       O(n)   (*with tail)
  Linked list delete/search     O(1)      O(n)       O(n)
  Circular list add             O(1)      O(1)       O(1)
  Doubly list back/forward      O(1)      O(1)       O(1)
  Graph BFS / DFS               O(V+E)    O(V+E)     O(V+E)
  BST traversals                O(n)      O(n)       O(n)
""")


# ------------------------------------------------------------------
# 9. MENU
# ------------------------------------------------------------------
MENU = """
==================== AI HUB (Multi-Agent) ====================
 1. Enter prompt (Master Agent decides)
 2. Prompt history (Singly LL) + reverse
 3. Last 5 prompts (Circular LL)
 4. Back / Forward (Doubly LL)
 5. Search AI tool (BST + Binary Search)
 6. All tools sorted + traversals (BST)
 7. Agent network (Graph BFS / DFS / shortest path)
 8. Time complexity benchmark + table
 9. Hash table view (keywords, collisions)
 0. Exit
==============================================================="""


def main():
    master = MasterAgent()
    print(f"Loaded {len(TOOLS)} AI tools, {len(master.agents)} agents + Master.")
    while True:
        print(MENU)
        ch = input("Choice: ").strip()
        if ch == "1":
            p = input("Enter your prompt: ").strip()
            if p:
                master.handle(p)
        elif ch == "2":
            print("  History:", master.history.to_list())
            master.history.reverse()
            print("  Reversed:", master.history.to_list())
            master.history.reverse()                 # restore order
        elif ch == "3":
            print("  Last 5:", master.recent.to_list())
        elif ch == "4":
            a = input("  (b)ack or (f)orward? ").strip().lower()
            r = master.browser.back() if a == "b" else master.browser.forward()
            print("  ->", r if r else "No more history in that direction")
        elif ch == "5":
            name = input("  Tool name: ").strip()
            node = master.bst.search(name)
            i1 = binary_search_iter(master.sorted_names, name)
            i2 = binary_search_rec(master.sorted_names, name, 0, len(master.sorted_names) - 1)
            if node:
                print(f"  Found '{node.key}' -> {node.agent} Agent")
                print(f"  Binary search index: iterative={i1}, recursive={i2}")
            else:
                print("  Tool not found.")
        elif ch == "6":
            print("  Inorder   :", master.bst.inorder())
            print("  Preorder  :", master.bst.preorder())
            print("  Postorder :", master.bst.postorder())
            print("  Tree height:", master.bst.height())
        elif ch == "7":
            print("  BFS from Master:", master.graph.bfs("Master"))
            print("  DFS from Master:", master.graph.dfs("Master"))
            print("  Path Research -> Video:", master.graph.shortest_path("Research", "Video"))
        elif ch == "8":
            benchmark()
            complexity_table()
        elif ch == "9":
            master.keywords.show()
        elif ch == "0":
            print("Goodbye!")
            break
        else:
            print("  Invalid choice.")


if __name__ == "__main__":
    main()