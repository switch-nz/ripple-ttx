<?php get_header(); ?>
<div class="pagehead"><div class="wrap">
  <h1><?php echo is_search() ? 'Search: ' . esc_html(get_search_query()) : (is_archive() ? esc_html(single_term_title('', false)) : esc_html(ripple_site('news_title', 'News'))); ?></h1>
<?php if (is_search()) { get_search_form(); } ?>
</div></div>
<div class="wrap article">
<?php if (have_posts()) : ?>
<ul class="newslist full">
<?php while (have_posts()) : the_post(); ?>
  <li><a href="<?php the_permalink(); ?>"><?php if (get_post_type() === 'post') : ?><span class="date"><?php echo esc_html(get_the_date('j F Y')); ?></span><?php endif; ?><span class="what"><?php the_title(); ?></span><span class="more"><?php echo esc_html(wp_trim_words(wp_strip_all_tags(strip_shortcodes(has_excerpt() ? get_the_excerpt() : get_the_content())), 28)); ?></span></a></li>
<?php endwhile; ?>
</ul>
<?php the_posts_pagination(); else : ?>
<p>Nothing matched. Try different words, or start again from the <a href="<?php echo esc_url(home_url('/')); ?>">home page</a>.</p>
<?php endif; ?>
</div>
<?php get_footer();
