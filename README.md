# Solution

## How to run

```
docker compose run main
```

## Poetry

```
docker compose poetry lock
docker compose poetry add ...
```

## Notes

### Client

Chose `cryptoxlib` because it looks trustworthy.

### `cryptoxlib` and `cgi`

There is a problem with current version published at PyPI which uses too old `aiohttp`; however, GitHub repository already contains the fix:
```
cryptoxlib-aio = {git = "https://github.com/nardew/cryptoxlib-aio.git", rev="3fb114e2e4d5ad87aaf7fdbc24dd9a9d2bdc6ee8"}
```

### `cryptoxlib` and Python 3.13

I had to patch the library to support Python 3.13, thus the submodule.

### File structure

Decided to not overcomplicate it with nesting.

## Issues

### Client does not report about connectivity problems

It seems to silently reconnect, and most likely lose messages. I encountered that when I put PC to sleep and switched Wi-Fi network. Can be solved by changing client, patching or setting it up properly.

### Depth subscription with levels limit can be unreliable potentially

Thus, setting levels to 0 (no levels). We don't know, however if there is some global limit; if we move to its edge, we
would probably need to re-request the book again.

### Configuration

Configuration management is out of scope.

### Slow market trading

We can't reliably distinguish absence of updates and updates which were lost.

### Correct condition on applying updates

Binance recommendation seems to be not very reliable (please see `pair_book.py`).

### Code is too complicated

Unfortunately, there was no time to improve it.
