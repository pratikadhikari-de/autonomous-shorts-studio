import unittest
from hardware import select

class HardwareTests(unittest.TestCase):
    def machine(self, ram, vram=0):
        return {"ram_available_gib":ram,"ram_total_gib":ram,"disk_free_gib":100,
                "cpu_threads":8,"gpus":[{"index":0,"free_gib":vram}] if vram else []}
    def test_cpu(self):
        plan = select(self.machine(16))
        self.assertEqual(plan["execution"], "serial")
        self.assertEqual(plan["voices"][0]["engine"], "qwen3")
        self.assertEqual(plan["voices"][-1]["engine"], "kokoro")
    def test_gpu(self):
        plan = select(self.machine(32,16))
        self.assertEqual(plan["voices"][0]["size"], "1.7B")
        self.assertEqual(plan["voices"][0]["device"], "cuda")
    def test_low_memory(self):
        with self.assertRaises(RuntimeError):
            select(self.machine(4))
