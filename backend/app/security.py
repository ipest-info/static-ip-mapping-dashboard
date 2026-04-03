import bcrypt

# bcrypt 的约束：password bytes 最长 72 bytes（超过会抛 ValueError）。
_MAX_BCRYPT_PASSWORD_BYTES = 72


def _to_bcrypt_password_bytes(plain_password: str) -> bytes:
    pw_bytes = (plain_password or "").encode("utf-8")
    if len(pw_bytes) > _MAX_BCRYPT_PASSWORD_BYTES:
        # bcrypt 只会使用前 72 bytes；这里显式截断，避免运行时直接抛异常。
        pw_bytes = pw_bytes[:_MAX_BCRYPT_PASSWORD_BYTES]
    return pw_bytes


def verify_password(plain_password: str, hashed_password: str) -> bool:
    if not hashed_password:
        return False
    pw_bytes = _to_bcrypt_password_bytes(plain_password)
    hash_bytes = hashed_password.encode("utf-8")
    return bcrypt.checkpw(pw_bytes, hash_bytes)


def hash_password(password: str) -> str:
    pw_bytes = _to_bcrypt_password_bytes(password)
    salt = bcrypt.gensalt(rounds=12)
    hashed = bcrypt.hashpw(pw_bytes, salt)
    return hashed.decode("utf-8")



if __name__ == "__main__":
    print(hash_password("admin123"))