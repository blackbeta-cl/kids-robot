import sys
from ai_edge_litert.interpreter import Interpreter
for m in sys.argv[1:]:
    i = Interpreter(model_path=m); i.allocate_tensors()
    ops = [o['op_name'] for o in i._get_ops_details()]
    from collections import Counter
    print("==", m, len(ops), "ops"); print(sorted(Counter(ops).items()))
    print(" entradas:", [(d['name'][-30:], list(d['shape']), d['dtype'].__name__) for d in i.get_input_details()])
    print(" salidas:", [(d['name'][-30:], list(d['shape']), d['dtype'].__name__) for d in i.get_output_details()])
    det = i.get_tensor_details()
    print(" tensores:", len(det), "; variables/estado:", sum(1 for d in det if 'state' in d['name'].lower() or 'var' in d['name'].lower()))
