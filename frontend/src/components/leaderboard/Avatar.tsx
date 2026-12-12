import { initials } from '../../leaderboard'
import styles from './Avatar.module.css'

type AvatarProps = {
  name: string
  size?: 'small' | 'large'
}

// Round badge with the player's initials. Decorative: the name is always written next to it.
export default function Avatar({ name, size = 'small' }: AvatarProps) {
  return (
    <span className={`${styles.avatar} ${styles[size]}`} aria-hidden="true">
      {initials(name)}
    </span>
  )
}
