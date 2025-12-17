import cryptoxlib.Pair


class Pair(cryptoxlib.Pair.Pair):
    def __init__(self, *args):
        super().__init__(*args)

    @property
    def name(self):
        return f"{self.base}{self.quote}"
