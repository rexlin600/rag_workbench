from langchain_text_splitters import RecursiveCharacterTextSplitter

def _merge_with_overlap(prev: str, tail: str) -> str:
    max_check = min(len(prev), len(tail))
    for size in range(max_check, 0, -1):
        if prev.endswith(tail[:size]):
            return prev + tail[size:]
    return prev + tail

def test_split():
    parent_text = "青牛镇\n\n" + "这是一个小城，说是小城其实只是一个大点的镇子，名字也叫青牛镇，只有那些住在附近山沟里、没啥见识的土人，才“青牛城”“青牛城”的叫个不停。\n" * 10
    
    child_chunk_size = 512
    child_chunk_overlap = 64
    child_separators = ["\n\n", "\n", "。", " ", ""]
    
    child_splitter = RecursiveCharacterTextSplitter(
        chunk_size=child_chunk_size,
        chunk_overlap=child_chunk_overlap,
        separators=child_separators,
        keep_separator="end",
    )
    
    children = child_splitter.split_text(parent_text)
    print(f"Original children count: {len(children)}")
    
    # 模拟首部合并
    min_head = max(child_chunk_overlap, child_chunk_size // 4)
    if len(children) > 1 and len(children[0]) < min_head:
        print(f"Merging Child #0 (len={len(children[0])}) into Child #1")
        # 注意这里合并方向和尾部合并相反，是 0 合并到 1
        # 但 _merge_with_overlap 是 prev + tail
        merged = _merge_with_overlap(children[0], children[1])
        children = [merged] + children[2:]
    
    print(f"Final children count: {len(children)}")
    for i, child in enumerate(children):
        print(f"Child #{i} (len={len(child)}):")
        print(f"---START---\n{child}\n---END---")
        print("-" * 20)

if __name__ == "__main__":
    test_split()
