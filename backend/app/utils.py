def truncate(text, n=200):
    if not text:
        return ''
    return text if len(text) <= n else text[:n-1] + '…'
